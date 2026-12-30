"""Cloudflare Workers AI free-tier TTS service (@cf/deepgram/aura-2-en)."""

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


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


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


def _chunk_text_for_tts(text: str, max_chars: int = 1500) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: List[str] = []
    current = ""
    for sent in re.split(r"(?<=[.!?。！？])\s+", cleaned):
        if not sent:
            continue
        if len(current) + len(sent) + 1 <= max_chars:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            if len(sent) <= max_chars:
                current = sent
            else:
                for i in range(0, len(sent), max_chars):
                    chunks.append(sent[i : i + max_chars])
                current = ""
    if current:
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
        effective_lang = _detect_effective_lang(text, lang)
        headers = {"Content-Type": "application/json"}
        if self._use_worker:
            if self.worker_secret:
                headers["X-TTS-Secret"] = self.worker_secret
        else:
            headers["Authorization"] = f"Bearer {self.api_token}"

        chunks = _chunk_text_for_tts(text)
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
            return await self._synthesize_edge_fallback(text=text, speaker=speaker, lang="zh")

        # Tier 0 (English): Local LAN Kokoro-82M (free, ultra-natural podcast voices on laptop Mac)
        if self.kokoro_url and time.time() >= self._kokoro_unavailable_until:
            kokoro_audio = await self._try_synthesize_kokoro(text=text, speaker=speaker, lang=effective_lang)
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
            return await self._synthesize_edge_fallback(text=text, speaker=speaker, lang=effective_lang)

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
            return await self._synthesize_edge_fallback(text=text, speaker=speaker, lang=effective_lang)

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
            ciga_voice = "uncle_fu" if speaker in ("orion", "apollo") else "serena"
        else:
            ciga_voice = _OMLX_CIGA_TTS_VOICE_MAP.get(speaker, "serena")

        endpoint = f"{self.omlx_base_url}/audio/speech"
        headers = {
            "Authorization": f"Bearer {self.omlx_api_key}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(connect=4.0, read=45.0, write=15.0, pool=5.0)
        audio_parts: List[bytes] = []
        try:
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
            logger.warning("Mac Mini ciga-tts unreachable (%s), falling back to Cloudflare/edge-tts", exc)
            return None

    async def _synthesize_edge_fallback(
        self,
        text: str,
        speaker: str,
        lang: Optional[str] = None,
    ) -> bytes:
        import edge_tts

        if lang and lang.startswith("zh"):
            edge_voice = "zh-CN-YunxiNeural" if speaker in ("orion", "apollo") else "zh-CN-XiaoxiaoNeural"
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
