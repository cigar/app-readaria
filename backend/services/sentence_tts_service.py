"""Sentence-level TTS synthesis, voice persona registry, and timing cache."""

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from core.config.settings import TTS_VOICE_CATALOG, settings
except ImportError:  # Allows standalone unit tests without full backend deps
    TTS_VOICE_CATALOG = {}
    settings = None

logger = logging.getLogger(__name__)

# Friendly speaker personas mapped to English neural voices (Edge / Azure / OpenAI compatible)
VOICE_PERSONAS: List[Dict[str, Any]] = [
    {
        "id": "jack",
        "name": "Jack",
        "gender": "male",
        "accent": "en-US",
        "description": "美式男声（沉稳清晰）",
        "edge_voice": "en-US-GuyNeural",
        "azure_voice": "en-US-Andrew:DragonLatestNeural",
        "openai_voice": "onyx",
        "cloudflare_voice": "orion",
        "is_default": True,
    },
    {
        "id": "rose",
        "name": "Rose",
        "gender": "female",
        "accent": "en-US",
        "description": "美式女声（自然亲切）",
        "edge_voice": "en-US-JennyNeural",
        "azure_voice": "en-US-Ava:DragonLatestNeural",
        "openai_voice": "nova",
        "cloudflare_voice": "luna",
        "is_default": False,
    },
    {
        "id": "oliver",
        "name": "Oliver",
        "gender": "male",
        "accent": "en-GB",
        "description": "英式男声（BBC 播音感）",
        "edge_voice": "en-GB-RyanNeural",
        "azure_voice": "en-US-Jimmie:DragonHDFlashLatestNeural",
        "openai_voice": "echo",
        "cloudflare_voice": "apollo",
        "is_default": False,
    },
    {
        "id": "emma",
        "name": "Emma",
        "gender": "female",
        "accent": "en-GB",
        "description": "英式女声（优雅清晰）",
        "edge_voice": "en-GB-SoniaNeural",
        "azure_voice": "en-US-Tiana:DragonHDFlashLatestNeural",
        "openai_voice": "shimmer",
        "cloudflare_voice": "athena",
        "is_default": False,
    },
]

_PERSONA_BY_ID = {v["id"]: v for v in VOICE_PERSONAS}


def list_available_voices() -> List[Dict[str, Any]]:
    """Return user-selectable speaker personas plus catalog voices."""
    return list(VOICE_PERSONAS)


def resolve_voice_persona(voice_id: Optional[str]) -> Dict[str, Any]:
    """Resolve a persona alias (e.g. 'jack', 'rose') or fallback to default."""
    if voice_id:
        key = voice_id.strip().lower()
        if key in _PERSONA_BY_ID:
            return _PERSONA_BY_ID[key]
        # Check catalog IDs directly
        for lang_voices in TTS_VOICE_CATALOG.values():
            for entry in lang_voices:
                if entry["id"].lower() == key or entry["name"].lower() == key:
                    return {
                        "id": entry["id"],
                        "name": entry["name"],
                        "gender": entry.get("gender", "female"),
                        "accent": "en-US" if entry.get("lang") == "en" else "zh-CN",
                        "description": entry.get("description", ""),
                        "edge_voice": entry["id"],
                        "azure_voice": entry["id"],
                        "openai_voice": "alloy",
                        "is_default": entry.get("is_default", False),
                    }
    return VOICE_PERSONAS[0]


def split_article_sentences(text: str) -> List[str]:
    """Split English/mixed article text into clean sentences, preserving decimals & abbreviations."""
    if not text:
        return []
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\s+", " ", plain).strip()
    if not plain:
        return []

    # Protect common abbreviations and decimal numbers from naive period splitting
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", plain)
    for abbr in ("Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "Sr.", "Jr.", "U.S.", "U.K.", "e.g.", "i.e.", "vs."):
        protected = protected.replace(abbr, abbr.replace(".", "<DOT>"))

    raw_parts = re.split(r"(?<=[.!?。！？])\s+", protected)
    sentences: List[str] = []
    for part in raw_parts:
        restored = part.replace("<DOT>", ".").strip()
        if restored:
            sentences.append(restored)
    return sentences


def estimate_sentence_timings(sentences: List[str], words_per_minute: int = 155) -> List[Dict[str, Any]]:
    """Estimate [start_ms, end_ms] per sentence when exact audio boundary metadata is unavailable."""
    ms_per_word = 60000.0 / max(words_per_minute, 80)
    cursor_ms = 0
    timings: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sentences):
        word_count = max(1, len(sent.split()))
        dur_ms = max(900, int(round(word_count * ms_per_word)) + 250)
        timings.append(
            {
                "index": idx,
                "start_ms": cursor_ms,
                "end_ms": cursor_ms + dur_ms,
                "duration_ms": dur_ms,
            }
        )
        cursor_ms += dur_ms
    return timings


class SentenceTTSService:
    """Prepares & caches article audio + sentence-level timings per speaker."""

    def __init__(self, db_manager: Any, speech_service: Any = None, audio_cache_dir: Optional[str] = None):
        self.db_manager = db_manager
        self.speech_service = speech_service
        self.audio_cache_dir = Path(
            audio_cache_dir or getattr(settings, "tts_cache_dir", None) or "/tmp/readaria_tts_cache"
        )
        self.audio_cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_cached_record(self, article_id: int, voice_id: str) -> Optional[Dict[str, Any]]:
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT sentences_json, timings_json, audio_path, duration_ms
                    FROM article_sentence_timings
                    WHERE article_id = %s AND voice_id = %s
                    """,
                    (article_id, voice_id),
                )
                row = cur.fetchone()
        if not row:
            return None
        return {
            "article_id": article_id,
            "voice_id": voice_id,
            "sentences": row[0] if isinstance(row[0], list) else json.loads(row[0] or "[]"),
            "timings": row[1] if isinstance(row[1], list) else json.loads(row[1] or "[]"),
            "audio_path": row[2],
            "duration_ms": row[3] or 0,
            "cached": True,
        }

    def _save_cached_record(
        self,
        article_id: int,
        voice_id: str,
        sentences: List[str],
        timings: List[Dict[str, Any]],
        audio_path: Optional[str],
        duration_ms: int,
    ) -> None:
        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO article_sentence_timings
                        (article_id, voice_id, sentences_json, timings_json, audio_path, duration_ms)
                    VALUES (%s, %s, %s::jsonb, %s::jsonb, %s, %s)
                    ON CONFLICT (article_id, voice_id) DO UPDATE SET
                        sentences_json = EXCLUDED.sentences_json,
                        timings_json = EXCLUDED.timings_json,
                        audio_path = COALESCE(EXCLUDED.audio_path, article_sentence_timings.audio_path),
                        duration_ms = EXCLUDED.duration_ms
                    """,
                    (
                        article_id,
                        voice_id,
                        json.dumps(sentences, ensure_ascii=False),
                        json.dumps(timings),
                        audio_path,
                        duration_ms,
                    ),
                )
                self.db_manager.pg_conn.commit()

    async def prepare_article_tts(
        self,
        article_id: int,
        text: str,
        voice_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return sentence list, timings, and cached/synthesized audio path for `(article_id, voice_id)`."""
        persona = resolve_voice_persona(voice_id)
        resolved_id = persona["id"]

        cached = self._get_cached_record(article_id, resolved_id)
        if cached and cached.get("audio_path") and Path(cached["audio_path"]).exists():
            cached["voice"] = persona
            return cached

        sentences = split_article_sentences(text)
        timings = estimate_sentence_timings(sentences)
        duration_ms = timings[-1]["end_ms"] if timings else 0
        audio_path: Optional[str] = None

        if self.speech_service is not None and sentences:
            plain_text = " ".join(sentences)
            provider = getattr(settings, "tts_provider", "openai").lower()
            provider_voice = (
                persona["azure_voice"]
                if provider == "azure"
                else persona["openai_voice"]
                if provider == "openai"
                else persona.get("cloudflare_voice", "luna")
                if provider == "cloudflare"
                else persona["edge_voice"]
            )
            try:
                audio_bytes = await self.speech_service.synthesize(
                    text=plain_text,
                    article_id=str(article_id),
                    lang="en",
                    voice=provider_voice,
                    use_cache=True,
                )
                if audio_bytes:
                    digest = hashlib.sha256(f"{article_id}:{resolved_id}".encode()).hexdigest()[:12]
                    out_file = self.audio_cache_dir / f"article_{article_id}_{resolved_id}_{digest}.mp3"
                    out_file.write_bytes(audio_bytes)
                    audio_path = str(out_file)
            except Exception as exc:
                logger.warning(
                    "TTS synthesis failed for article=%s voice=%s, returning sentence timings for client TTS fallback: %s",
                    article_id,
                    resolved_id,
                    exc,
                )

        self._save_cached_record(
            article_id=article_id,
            voice_id=resolved_id,
            sentences=sentences,
            timings=timings,
            audio_path=audio_path,
            duration_ms=duration_ms,
        )

        return {
            "article_id": article_id,
            "voice_id": resolved_id,
            "voice": persona,
            "sentences": sentences,
            "timings": timings,
            "audio_path": audio_path,
            "duration_ms": duration_ms,
            "cached": False,
        }
