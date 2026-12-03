"""API routes for multi-voice TTS synthesis, sentence timings, and playback modes."""

import hashlib
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable, Deque, Dict, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from backend.services.sentence_tts_service import (
    SentenceTTSService,
    list_available_voices,
)

# Per-user rate limits for uncached TTS synthesis (prevents abuse / quota exhaustion)
SPEAK_RATE_LIMIT_PER_MIN = 40
SPEAK_DAILY_LIMIT = 300


class PrepareTTSRequest(BaseModel):
    voice_id: str = "jack"


class SynthesizeTextRequest(BaseModel):
    text: str
    voice_id: str = "jack"
    lang: str = "en"


class PlaybackModeRequest(BaseModel):
    play_mode: Literal["sequential", "single_once", "single_loop"]


class _UserRateLimiter:
    """Lightweight in-memory per-user sliding window limiter (1m + 24h)."""

    def __init__(self, per_minute: int, per_day: int) -> None:
        self.per_minute = per_minute
        self.per_day = per_day
        self._minute_hits: Dict[Any, Deque[float]] = defaultdict(deque)
        self._day_hits: Dict[Any, Deque[float]] = defaultdict(deque)

    def check_and_record(self, user_id: Any) -> None:
        now = time.monotonic()
        m_q = self._minute_hits[user_id]
        while m_q and now - m_q[0] > 60.0:
            m_q.popleft()
        if len(m_q) >= self.per_minute:
            raise HTTPException(
                status_code=429,
                detail="TTS rate limit exceeded (too many requests per minute). Please retry shortly.",
            )

        d_q = self._day_hits[user_id]
        while d_q and now - d_q[0] > 86400.0:
            d_q.popleft()
        if len(d_q) >= self.per_day:
            raise HTTPException(
                status_code=429,
                detail="Daily TTS synthesis limit reached. Please try again tomorrow.",
            )

        m_q.append(now)
        d_q.append(now)


def create_tts_sync_router(
    *,
    db_manager: Any,
    speech_service: Any,
    get_current_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tts", tags=["tts-sync"])
    tts_service = SentenceTTSService(db_manager=db_manager, speech_service=speech_service)
    speak_limiter = _UserRateLimiter(
        per_minute=SPEAK_RATE_LIMIT_PER_MIN,
        per_day=SPEAK_DAILY_LIMIT,
    )

    @router.get("/voices")
    async def get_voices():
        return {"voices": list_available_voices()}

    @router.post("/speak")
    async def synthesize_text_audio(
        payload: SynthesizeTextRequest,
        current_user: dict = Depends(get_current_user),
    ):
        text = (payload.text or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Text is required")
        if len(text) > 3000:
            text = text[:3000]
        voice_id = (payload.voice_id or "jack").strip().lower()
        cache_dir = Path("audio_cache/synth")
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_key = hashlib.sha256(f"kokoro_v1:{voice_id}:{payload.lang}:{text}".encode("utf-8")).hexdigest()
        cache_file = cache_dir / f"{cache_key}.mp3"
        if cache_file.exists() and cache_file.stat().st_size > 500:
            return FileResponse(path=str(cache_file), media_type="audio/mpeg", filename=cache_file.name)

        # Rate-limit uncached syntheses per authenticated user
        speak_limiter.check_and_record(current_user["id"])

        audio_bytes = await speech_service.synthesize(
            text=text,
            voice=voice_id,
            lang=payload.lang,
            use_cache=False,
        )
        if not audio_bytes or len(audio_bytes) < 200:
            raise HTTPException(status_code=502, detail="TTS synthesis failed")
        cache_file.write_bytes(audio_bytes)
        return Response(content=audio_bytes, media_type="audio/mpeg")

    @router.post("/articles/{article_id}/prepare")
    async def prepare_article_audio(
        article_id: int,
        payload: PrepareTTSRequest,
        current_user: dict = Depends(get_current_user),
    ):
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT title, content, summary FROM global_articles WHERE id = %s",
                    (article_id,),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")

        title, content, summary = row[0] or "", row[1] or "", row[2] or ""
        text = content or summary or title
        result = await tts_service.prepare_article_tts(
            article_id=article_id,
            text=text,
            voice_id=payload.voice_id,
        )
        audio_url = (
            f"/api/v1/tts/articles/{article_id}/audio/{result['voice_id']}"
            if result.get("audio_path")
            else None
        )
        return {
            "article_id": article_id,
            "voice_id": result["voice_id"],
            "voice": result["voice"],
            "sentences": result["sentences"],
            "timings": result["timings"],
            "duration_ms": result["duration_ms"],
            "audio_url": audio_url,
            "cached": result["cached"],
        }

    @router.get("/articles/{article_id}/audio/{voice_id}")
    async def stream_prepared_audio(article_id: int, voice_id: str):
        cached = tts_service._get_cached_record(article_id, voice_id.lower())
        if not cached or not cached.get("audio_path"):
            raise HTTPException(status_code=404, detail="Prepared audio not found")
        audio_file = Path(cached["audio_path"])
        if not audio_file.exists():
            raise HTTPException(status_code=404, detail="Audio file missing on disk")
        return FileResponse(path=str(audio_file), media_type="audio/mpeg", filename=audio_file.name)

    @router.get("/playback-mode")
    async def get_playback_mode(current_user: dict = Depends(get_current_user)):
        user_id = current_user["id"]
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT play_mode FROM user_playback_state WHERE user_id = %s",
                    (user_id,),
                )
                row = cur.fetchone()
        return {"play_mode": row[0] if row else "sequential"}

    @router.put("/playback-mode")
    async def update_playback_mode(
        payload: PlaybackModeRequest,
        current_user: dict = Depends(get_current_user),
    ):
        user_id = current_user["id"]
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO user_playback_state (user_id, play_mode)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE SET
                        play_mode = EXCLUDED.play_mode
                    """,
                    (user_id, payload.play_mode),
                )
                db_manager.pg_conn.commit()
        return {"play_mode": payload.play_mode}

    return router
