"""Cloudflare Workers AI free-tier TTS service (@cf/deepgram/aura-2-en)."""

import logging
from typing import AsyncIterator, Optional

import httpx

from backend.nlp.speech_service import SpeechService

logger = logging.getLogger(__name__)

_DEFAULT_SPEAKER_MAP = {
    "jack": "orion",
    "rose": "luna",
    "oliver": "apollo",
    "emma": "athena",
}


class CloudflareSpeechService(SpeechService):
    """Cloudflare Workers AI TTS client (supports Worker endpoint or Direct REST API)."""

    def __init__(self, settings):
        self.worker_url = (getattr(settings, "cloudflare_tts_worker_url", "") or "").strip()
        self.worker_secret = (getattr(settings, "cloudflare_tts_worker_secret", "") or "").strip()
        self.account_id = (getattr(settings, "cloudflare_account_id", "") or "").strip()
        self.api_token = (getattr(settings, "cloudflare_api_token", "") or "").strip()
        self.model = getattr(settings, "cloudflare_tts_model", "@cf/deepgram/aura-2-en")
        self.default_speaker = getattr(settings, "cloudflare_tts_speaker", "luna")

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
        return _DEFAULT_SPEAKER_MAP.get(low, low)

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
        payload = {"text": text, "speaker": speaker, "model": self.model}
        headers = {"Content-Type": "application/json"}
        if self._use_worker:
            if self.worker_secret:
                headers["X-TTS-Secret"] = self.worker_secret
        else:
            headers["Authorization"] = f"Bearer {self.api_token}"

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(self.endpoint, json=payload, headers=headers)
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"Cloudflare TTS failed ({resp.status_code}): {resp.text[:300]}"
                )
            return resp.content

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
