"""Cloudflare Workers AI free-tier TTS service (@cf/deepgram/aura-2-en)."""

import asyncio
import hashlib
import logging
import re
import time
from typing import AsyncIterator, List, Optional

import httpx

from backend.nlp.speech_service import SpeechService

logger = logging.getLogger(__name__)

_VALID_AURA_SPEAKERS = {
    "amalthea", "andromeda", "apollo", "arcas", "aries", "asteria", "athena", "atlas",
    "aurora", "callista", "cora", "cordelia", "delia", "draco", "electra", "harmonia",
    "helena", "hera", "hermes", "hyperion", "iris", "janus", "juno", "jupiter",
    "luna", "mars", "minerva", "neptune", "odysseus", "ophelia", "orion", "orpheus",
    "pandora", "phoebe", "pluto", "saturn", "thalia", "theia", "vesta", "zeus",
}

_DEFAULT_SPEAKER_MAP = {
    "jack": "orion",
    "rose": "luna",
    "oliver": "apollo",
    "emma": "athena",
    "default": "luna",
    "en-us-tiana:dragonhdflashlatestneural": "luna",
    "en-us-jimmie:dragonhdflashlatestneural": "orion",
    "en-us-ava:dragonlatestneural": "athena",
    "en-us-andrew:dragonlatestneural": "apollo",
    "zh-cn-xiaoxiao:dragonhdflashlatestneural": "luna",
    "zh-cn-yunyi:dragonhdflashlatestneural": "orion",
    "zh-cn-yunyangneural": "apollo",
    "zh-cn-xiaoyi:dragonhdflashlatestneural": "asteria",
    "zh-cn-xiaohan:dragonhdflashlatestneural": "athena",
    "zh-cn-xiaoshuang:dragonhdflashlatestneural": "luna",
}

_EDGE_FALLBACK_VOICE_MAP = {
    "orion": "en-US-GuyNeural",
    "luna": "en-US-JennyNeural",
    "apollo": "en-GB-RyanNeural",
    "athena": "en-GB-SoniaNeural",
    "asteria": "en-US-AriaNeural",
}

_KOKORO_VOICE_MAP = {
    "orion": "am_michael",
    "luna": "af_heart",
    "apollo": "bm_george",
    "athena": "bf_emma",
    "asteria": "af_bella",
}

_OMLX_CIGA_TTS_VOICE_MAP = {
    "orion": "ryan",
    "luna": "serena",
    "apollo": "aiden",
    "athena": "vivian",
    "asteria": "serena",
}

_OMLX_CIGA_TTS_ZH_VOICE_MAP = {
    "orion": "uncle_fu",
    "luna": "serena",
    "apollo": "ryan",
    "athena": "vivian",
    "asteria": "serena",
}

_EDGE_FALLBACK_ZH_VOICE_MAP = {
    "orion": "zh-CN-YunxiNeural",
    "luna": "zh-CN-XiaoxiaoNeural",
    "apollo": "zh-CN-YunjianNeural",
    "athena": "zh-CN-XiaoyiNeural",
    "asteria": "zh-CN-XiaoxiaoNeural",
}


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SPEAKABLE_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]")
_NON_SPEECH_TAGS = (
    "script", "style", "noscript", "svg", "figure", "figcaption",
    "img", "picture", "source", "video", "audio", "iframe", "canvas",
    "object", "embed",
)


def sanitize_text_for_tts(text: str) -> str:
    """Strip HTML figures/images, Markdown images, URLs, captions, and glitch-inducing symbols."""
    raw = text or ""
    if not raw.strip():
        return ""

    # 1. Strip HTML non-speech elements (especially <figure>/<figcaption>/<img>/<svg>)
    if "<" in raw and ">" in raw:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(raw, "html.parser")
            for tag in soup(_NON_SPEECH_TAGS):
                tag.decompose()
            raw = soup.get_text(separator="\n", strip=True)
        except Exception:
            raw = re.sub(r"<[^>]+>", " ", raw)

    # 2. Strip Markdown images ![alt](url) / ![alt][ref] and convert [label](url) -> label
    raw = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", raw)
    raw = re.sub(r"!\[[^\]]*\]\[[^\]]*\]", " ", raw)
    raw = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", raw)

    # 3. Strip data URIs, bare URLs, and image filenames
    raw = re.sub(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+", " ", raw)
    raw = re.sub(r"https?://[^\s\)\]>\"']+", " ", raw)
    raw = re.sub(r"\bwww\.[^\s\)\]>\"']+", " ", raw)
    raw = re.sub(r"\b[\w./-]+\.(?:png|jpe?g|gif|webp|svg|bmp|heic|avif)\b", " ", raw, flags=re.IGNORECASE)

    # 4. Strip Chinese image placeholder tokens & caption boilerplate
    raw = re.sub(r"[\[【\(（]\s*图(?:片)?\s*\d*\s*[\]】\)）]", " ", raw)
    raw = re.sub(r"(?:图片|题图|配图)来源\s*[:：]\s*[^\n。！？，,\s]*", " ", raw)

    # 5. Strip decorative separators, zero-width chars, and emojis/pictographs that cause neural TTS noise
    raw = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", raw)
    raw = re.sub(r"[\U00010000-\U0010ffff]", " ", raw)
    raw = re.sub(r"[▲▼►◄▶▪■◆●★☆→←↑↓※•·|~^`]+", " ", raw)
    raw = re.sub(r"[-=_*#]{3,}", " ", raw)

    # 6. Normalize whitespace
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\s*\n\s*", "\n", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def _detect_effective_lang(text: str, explicit_lang: Optional[str] = None) -> str:
    """Detect whether text should be routed to Chinese (Mandarin/bilingual) or English TTS."""
    if explicit_lang and str(explicit_lang).strip().lower().startswith("zh"):
        return "zh"
    sample = text or ""
    cjk_count = len(_CJK_RE.findall(sample))
    if cjk_count >= 4:
        return "zh"
    non_ws = len(re.sub(r"\s+", "", sample))
    if non_ws > 0 and (cjk_count / non_ws) >= 0.15:
        return "zh"
    return "en"


def _chunk_text_for_tts(text: str, max_chars: Optional[int] = None, lang: str = "en") -> List[str]:
    cleaned = sanitize_text_for_tts(text)
    if not cleaned or not _SPEAKABLE_RE.search(cleaned):
        return []

    limit = max_chars if max_chars is not None else (240 if lang == "zh" else 1200)
    if len(cleaned) <= limit:
        return [cleaned]

    chunks: List[str] = []
    current = ""
    # Split on Chinese sentence punctuation (no space needed), newlines, or English punctuation + space
    parts = re.split(r"(?<=[。！？；\n])|(?<=[.!?])\s+", cleaned)
    for sent in parts:
        sent = sent.strip()
        if not sent or not _SPEAKABLE_RE.search(sent):
            continue
        sep = "" if lang == "zh" else " "
        candidate = f"{current}{sep}{sent}".strip() if current else sent
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(sent) <= limit:
                current = sent
            else:
                # Secondary split on commas/clauses before hard-slicing
                subparts = re.split(r"(?<=[，、,;；：:])", sent)
                buf = ""
                for sub in subparts:
                    sub = sub.strip()
                    if not sub or not _SPEAKABLE_RE.search(sub):
                        continue
                    if len(buf) + len(sub) <= limit:
                        buf = f"{buf}{sub}"
                    else:
                        if buf:
                            chunks.append(buf)
                        if len(sub) <= limit:
                            buf = sub
                        else:
                            for i in range(0, len(sub), limit):
                                piece = sub[i : i + limit].strip()
                                if piece and _SPEAKABLE_RE.search(piece):
                                    chunks.append(piece)
                            buf = ""
                current = buf
    if current and _SPEAKABLE_RE.search(current):
        chunks.append(current)
    return chunks


class CloudflareSpeechService(SpeechService):
    """Cloudflare Workers AI TTS client (supports Worker endpoint or Direct REST API)."""

    def __init__(self, settings):
        self.kokoro_url = (getattr(settings, "kokoro_tts_url", "") or "").strip()
        self.omlx_base_url = (getattr(settings, "openai_base_url", "") or "").strip().rstrip("/")
        self.omlx_api_key = (getattr(settings, "openai_api_key", "") or "").strip()
        self.worker_url = (getattr(settings, "cloudflare_tts_worker_url", "") or "").strip()
        self.worker_secret = (getattr(settings, "cloudflare_tts_worker_secret", "") or "").strip()
        self.account_id = (getattr(settings, "cloudflare_account_id", "") or "").strip()
        self.api_token = (getattr(settings, "cloudflare_api_token", "") or "").strip()
        self.model = getattr(settings, "cloudflare_tts_model", "@cf/deepgram/aura-2-en")
        self.default_speaker = getattr(settings, "cloudflare_tts_speaker", "luna")
        self._cf_quota_exhausted_until = 0.0
        self._kokoro_unavailable_until = 0.0
        self._ciga_tts_sem = asyncio.Semaphore(1)

        if self.worker_url:
            self.endpoint = self.worker_url
            self._use_worker = True
        elif self.account_id and self.api_token:
            self.endpoint = (
                f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}"
            )
            self._use_worker = False
        else:
            raise ValueError(
                "Cloudflare TTS 需要配置 CLOUDFLARE_TTS_WORKER_URL 或 CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN"
            )

    def _resolve_speaker(self, voice: Optional[str]) -> str:
        if not voice:
            return self.default_speaker
        low = voice.strip().lower()
        mapped = _DEFAULT_SPEAKER_MAP.get(low, low)
        if mapped in _VALID_AURA_SPEAKERS:
            return mapped
        if "male" in low or "yun" in low or "jimmie" in low or "andrew" in low:
            return "orion"
        return self.default_speaker

    def _get_cache_key(
        self,
        text: str,
        voice: Optional[str] = None,
        article_id: Optional[str] = None,
    ) -> str:
        speaker = self._resolve_speaker(voice)
        raw = f"cf:{self.model}:{speaker}:{article_id or ''}:{text}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def synthesize(
        self,
        text: str,
        article_id: Optional[str] = None,
        lang: Optional[str] = None,
        voice: Optional[str] = None,
        audio_format: Optional[str] = None,
        use_cache: bool = True,
    ) -> bytes:
        speaker = self._resolve_speaker(voice)
        sanitized_text = sanitize_text_for_tts(text)
        effective_lang = _detect_effective_lang(sanitized_text, lang)
        headers = {"Content-Type": "application/json"}
        if self._use_worker:
            if self.worker_secret:
                headers["X-TTS-Secret"] = self.worker_secret
        else:
            headers["Authorization"] = f"Bearer {self.api_token}"

        chunks = _chunk_text_for_tts(sanitized_text, lang=effective_lang)
        if not chunks:
            return b""

        # Chinese / Bilingual fast path:
        # Route directly to Mac Mini Qwen3-TTS (ciga-tts, native studio Mandarin + EN code-switching),
        # then Edge-TTS zh-CN neural voices — bypassing English-only Cloudflare aura-2-en & EN Kokoro.
        if effective_lang == "zh":
            if self.omlx_base_url and self.omlx_api_key:
                omlx_audio = await self._try_synthesize_omlx_ciga_tts(
                    chunks=chunks, speaker=speaker, lang="zh"
                )
                if omlx_audio:
                    return omlx_audio
            return await self._synthesize_edge_fallback(text=sanitized_text, speaker=speaker, lang="zh")

        # Tier 0 (English): Local LAN Kokoro-82M (free, ultra-natural podcast voices on laptop Mac)
        if self.kokoro_url and time.time() >= self._kokoro_unavailable_until:
            kokoro_audio = await self._try_synthesize_kokoro(text=sanitized_text, speaker=speaker, lang=effective_lang)
            if kokoro_audio:
                return kokoro_audio

        # Tier 0.5 (English): Always-on Mac Mini oMLX Qwen3-TTS (ciga-tts, unlimited local neural voices)
        if self.omlx_base_url and self.omlx_api_key:
            omlx_audio = await self._try_synthesize_omlx_ciga_tts(
                chunks=chunks, speaker=speaker, lang=effective_lang
            )
            if omlx_audio:
                return omlx_audio

        if time.time() < self._cf_quota_exhausted_until:
            return await self._synthesize_edge_fallback(text=sanitized_text, speaker=speaker, lang=effective_lang)

        audio_parts: List[bytes] = []
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                for chunk in chunks:
                    payload = {"text": chunk, "speaker": speaker, "model": self.model}
                    resp = await client.post(self.endpoint, json=payload, headers=headers)
                    if resp.status_code >= 400:
                        if "4006" in resp.text or "free allocation" in resp.text:
                            self._cf_quota_exhausted_until = time.time() + 1800
                        raise RuntimeError(
                            f"Cloudflare TTS failed ({resp.status_code}): {resp.text[:300]}"
                        )
                    audio_parts.append(resp.content)
            return b"".join(audio_parts)
        except Exception as cf_err:
            logger.warning("Cloudflare TTS unavailable (%s), falling back to edge-tts", cf_err)
            return await self._synthesize_edge_fallback(text=sanitized_text, speaker=speaker, lang=effective_lang)

    async def _try_synthesize_kokoro(
        self,
        text: str,
        speaker: str,
        lang: Optional[str] = None,
    ) -> Optional[bytes]:
        if lang and lang.startswith("zh"):
            kokoro_voice = "zm_yunxi" if speaker in ("orion", "apollo") else "zf_xiaoxiao"
        else:
            kokoro_voice = _KOKORO_VOICE_MAP.get(speaker, "af_heart")

        payload = {
            "model": "kokoro",
            "input": text,
            "voice": kokoro_voice,
            "response_format": "mp3",
            "speed": 1.0,
        }
        timeout = httpx.Timeout(connect=2.0, read=45.0, write=15.0, pool=5.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(self.kokoro_url, json=payload)
                if resp.status_code == 200 and len(resp.content) > 500:
                    return resp.content
                logger.warning("Kokoro TTS returned HTTP %s, falling back", resp.status_code)
        except Exception as exc:
            self._kokoro_unavailable_until = time.time() + 60.0
            logger.warning("Kokoro TTS unreachable (%s), cooling down 60s and falling back to Mac Mini ciga-tts", exc)
        return None

    async def _try_synthesize_omlx_ciga_tts(
        self,
        chunks: List[str],
        speaker: str,
        lang: Optional[str] = None,
    ) -> Optional[bytes]:
        if lang and lang.startswith("zh"):
            ciga_voice = _OMLX_CIGA_TTS_ZH_VOICE_MAP.get(speaker, "serena")
        else:
            ciga_voice = _OMLX_CIGA_TTS_VOICE_MAP.get(speaker, "serena")

        endpoint = f"{self.omlx_base_url}/audio/speech"
        headers = {
            "Authorization": f"Bearer {self.omlx_api_key}",
            "Content-Type": "application/json",
        }
        # 22s per-chunk read timeout ensures fast automatic fallback to edge-tts
        # well inside the 60s segment budget so long articles never stall or fail.
        timeout = httpx.Timeout(connect=3.0, read=22.0, write=10.0, pool=5.0)
        audio_parts: List[bytes] = []
        try:
            async with self._ciga_tts_sem:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    for chunk in chunks:
                        payload = {
                            "model": "ciga-tts",
                            "input": chunk,
                            "voice": ciga_voice,
                            "response_format": "mp3",
                        }
                        resp = await client.post(endpoint, json=payload, headers=headers)
                        if resp.status_code != 200 or len(resp.content) < 300:
                            logger.warning("Mac Mini ciga-tts returned HTTP %s, falling back", resp.status_code)
                            return None
                        audio_parts.append(resp.content)
            return b"".join(audio_parts)
        except Exception as exc:
            logger.warning("Mac Mini ciga-tts unreachable/slow (%s), falling back to edge-tts", exc)
            return None

    async def _synthesize_edge_fallback(
        self,
        text: str,
        speaker: str,
        lang: Optional[str] = None,
    ) -> bytes:
        import edge_tts

        if lang and lang.startswith("zh"):
            edge_voice = _EDGE_FALLBACK_ZH_VOICE_MAP.get(speaker, "zh-CN-XiaoxiaoNeural")
        else:
            edge_voice = _EDGE_FALLBACK_VOICE_MAP.get(speaker, "en-US-JennyNeural")

        communicate = edge_tts.Communicate(text, edge_voice)
        buf = bytearray()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    async def synthesize_stream(
        self,
        text: str,
        article_id: Optional[str] = None,
        lang: Optional[str] = None,
        voice: Optional[str] = None,
        audio_format: Optional[str] = None,
    ) -> AsyncIterator[bytes]:
        audio_bytes = await self.synthesize(
            text=text,
            article_id=article_id,
            lang=lang,
            voice=voice,
            audio_format=audio_format,
        )
        chunk_size = 16384
        for i in range(0, len(audio_bytes), chunk_size):
            yield audio_bytes[i : i + chunk_size]

    async def transcribe(
        self,
        audio: bytes,
        lang_hint: Optional[str] = None,
    ) -> str:
        raise NotImplementedError("CloudflareSpeechService 暂仅支持 TTS")
