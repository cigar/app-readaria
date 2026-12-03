"""API routes for English level test, vocabulary notebook (SRS), and grammar analysis."""

import hashlib
import time
from collections import defaultdict, deque
from typing import Any, Callable, Deque, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.services.learning_engine import (
    LEVEL_TEST_QUESTIONS,
    LearningEngine,
    evaluate_level_test,
    extract_level_highlights,
)
from backend.services.sentence_tts_service import split_article_sentences

AI_RATE_LIMIT_PER_MIN = 30
AI_DAILY_LIMIT = 200
AI_CACHE_MAX_SIZE = 512


class LevelTestSubmitRequest(BaseModel):
    answers: Dict[str, int]


class AddVocabRequest(BaseModel):
    word: str = Field(..., min_length=1, max_length=128)
    lemma: Optional[str] = None
    phonetic: Optional[str] = None
    definition_zh: Optional[str] = None
    definition_en: Optional[str] = None
    part_of_speech: Optional[str] = None
    cefr_level: Optional[str] = None
    article_id: Optional[int] = None
    sentence_index: Optional[int] = None
    context_sentence: Optional[str] = None


class ReviewVocabRequest(BaseModel):
    quality: int = Field(..., ge=0, le=5)


class SentenceAnalyzeRequest(BaseModel):
    sentence_index: int = Field(..., ge=0)
    sentence_text: Optional[str] = None
    reading_level: Optional[str] = None


class LookupWordAIRequest(BaseModel):
    word: str = Field(..., min_length=1, max_length=128)
    sentence: str = Field(..., min_length=1, max_length=2000)
    reading_level: Optional[str] = None


class ExplainSentenceAIRequest(BaseModel):
    sentence: str = Field(..., min_length=1, max_length=2000)
    reading_level: Optional[str] = None


class TranslateSentencesAIRequest(BaseModel):
    sentences: List[str] = Field(..., min_length=1, max_length=50)


class _AIRateLimiter:
    def __init__(self, per_minute: int, per_day: int) -> None:
        self.per_minute = per_minute
        self.per_day = per_day
        self._m: Dict[Any, Deque[float]] = defaultdict(deque)
        self._d: Dict[Any, Deque[float]] = defaultdict(deque)

    def check_and_record(self, user_id: Any) -> None:
        now = time.monotonic()
        mq = self._m[user_id]
        while mq and now - mq[0] > 60.0:
            mq.popleft()
        if len(mq) >= self.per_minute:
            raise HTTPException(status_code=429, detail="AI rate limit exceeded. Please retry shortly.")
        dq = self._d[user_id]
        while dq and now - dq[0] > 86400.0:
            dq.popleft()
        if len(dq) >= self.per_day:
            raise HTTPException(status_code=429, detail="Daily AI learning quota reached.")
        mq.append(now)
        dq.append(now)


def create_learning_router(
    *,
    db_manager: Any,
    get_current_user: Callable[..., Any],
    openai_client: Any = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/learning", tags=["learning"])
    engine = LearningEngine(db_manager=db_manager, openai_client=openai_client)
    ai_limiter = _AIRateLimiter(per_minute=AI_RATE_LIMIT_PER_MIN, per_day=AI_DAILY_LIMIT)
    ai_cache: Dict[str, Dict[str, Any]] = {}

    def _call_llm_json(prompt: str, max_tokens: int = 700) -> Optional[Dict[str, Any]]:
        from core.config.settings import settings as _app_settings

        if openai_client is not None:
            try:
                model_name = getattr(_app_settings, "openai_model", None) or "gpt-4o-mini"
                resp = openai_client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,
                )
                content = (resp.choices[0].message.content or "").strip()
                parsed = engine._parse_llm_json(content)
                if parsed:
                    return parsed
            except Exception:
                pass

        base_url = (getattr(_app_settings, "openai_base_url", "") or "").strip().rstrip("/")
        api_key = (getattr(_app_settings, "openai_api_key", "") or "").strip()
        model_name = (
            getattr(_app_settings, "openai_model", "") or "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
        ).strip()
        if not base_url or not api_key:
            return None

        endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 Readaria/1.0",
                    },
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                        "max_tokens": max_tokens,
                    },
                )
            if resp.status_code == 200:
                body = resp.json()
                content = (
                    ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                ).strip()
                return engine._parse_llm_json(content)
        except Exception:
            return None
        return None

    def _cache_put(key: str, val: Dict[str, Any]) -> None:
        if len(ai_cache) >= AI_CACHE_MAX_SIZE:
            ai_cache.pop(next(iter(ai_cache)))
        ai_cache[key] = val

    @router.get("/level-test")
    async def get_level_test():
        return {
            "questions": [
                {
                    "id": q["id"],
                    "level": q["level"],
                    "prompt": q["prompt"],
                    "options": q["options"],
                }
                for q in LEVEL_TEST_QUESTIONS
            ]
        }

    @router.post("/level-test/submit")
    async def submit_level_test(
        payload: LevelTestSubmitRequest,
        current_user: dict = Depends(get_current_user),
    ):
        result = evaluate_level_test(payload.answers)
        engine.save_user_level(
            user_id=current_user["id"],
            reading_level=result["reading_level"],
            score=result["score"],
        )
        return result

    @router.get("/profile")
    async def get_learning_profile(current_user: dict = Depends(get_current_user)):
        return engine.get_user_level(current_user["id"])

    @router.get("/articles/{article_id}/highlights")
    async def get_article_highlights(
        article_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT content, summary, title FROM global_articles WHERE id = %s",
                    (article_id,),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")

        text = row[0] or row[1] or row[2] or ""
        sentences = split_article_sentences(text)
        profile = engine.get_user_level(current_user["id"])
        vocab = engine.list_vocab_items(current_user["id"], due_only=False)
        known_words = {item["word"] for item in vocab if item["mastery_level"] >= 4}
        highlights = extract_level_highlights(
            sentences=sentences,
            reading_level=profile["reading_level"],
            known_words=known_words,
        )
        highlights["sentences"] = sentences
        return highlights

    @router.post("/articles/{article_id}/analyze-sentence")
    async def analyze_sentence(
        article_id: int,
        payload: SentenceAnalyzeRequest,
        current_user: dict = Depends(get_current_user),
    ):
        target_sentence = payload.sentence_text
        if not target_sentence:
            with db_manager.connection_scope():
                with db_manager.pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT content, summary, title FROM global_articles WHERE id = %s",
                        (article_id,),
                    )
                    row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Article not found")
            sentences = split_article_sentences(row[0] or row[1] or row[2] or "")
            if payload.sentence_index >= len(sentences):
                raise HTTPException(status_code=400, detail="sentence_index out of range")
            target_sentence = sentences[payload.sentence_index]

        profile = engine.get_user_level(current_user["id"])
        level = payload.reading_level or profile["reading_level"]
        return engine.analyze_sentence_with_cache(
            article_id=article_id,
            sentence_index=payload.sentence_index,
            target_sentence=target_sentence,
            reading_level=level,
        )

    @router.get("/vocab")
    async def list_vocab(
        due_only: bool = Query(default=False),
        current_user: dict = Depends(get_current_user),
    ):
        return {"items": engine.list_vocab_items(current_user["id"], due_only=due_only)}

    @router.post("/vocab")
    async def add_vocab(
        payload: AddVocabRequest,
        current_user: dict = Depends(get_current_user),
    ):
        return engine.add_vocab_item(current_user["id"], payload.model_dump())

    @router.post("/vocab/{vocab_id}/review")
    async def review_vocab(
        vocab_id: int,
        payload: ReviewVocabRequest,
        current_user: dict = Depends(get_current_user),
    ):
        res = engine.review_vocab_item(current_user["id"], vocab_id, payload.quality)
        if not res:
            raise HTTPException(status_code=404, detail="Vocab item not found")
        return res

    @router.post("/ai/lookup-word")
    async def ai_lookup_word(
        payload: LookupWordAIRequest,
        current_user: dict = Depends(get_current_user),
    ):
        profile = engine.get_user_level(current_user["id"])
        level = payload.reading_level or profile["reading_level"]
        cache_key = hashlib.sha256(
            f"lookup:{level}:{payload.word.lower()}:{payload.sentence}".encode("utf-8")
        ).hexdigest()
        if cache_key in ai_cache:
            return ai_cache[cache_key]

        ai_limiter.check_and_record(current_user["id"])
        prompt = (
            f"You are an English dictionary tutor for a {level} Chinese learner.\n"
            f'Explain the word "{payload.word}" in the sentence: "{payload.sentence}".\n'
            "Return ONLY valid JSON with keys: lemma (string), phonetic (IPA string), "
            "partOfSpeech (string like n./v./adj.), baseMeaning (concise Chinese), "
            "contextualMeaning (Chinese explanation in this sentence)."
        )
        parsed = _call_llm_json(prompt, max_tokens=500)
        if not parsed:
            raise HTTPException(status_code=503, detail="AI dictionary service unavailable")
        _cache_put(cache_key, parsed)
        return parsed

    @router.post("/ai/explain-sentence")
    async def ai_explain_sentence(
        payload: ExplainSentenceAIRequest,
        current_user: dict = Depends(get_current_user),
    ):
        profile = engine.get_user_level(current_user["id"])
        level = payload.reading_level or profile["reading_level"]
        cache_key = hashlib.sha256(
            f"explain:{level}:{payload.sentence}".encode("utf-8")
        ).hexdigest()
        if cache_key in ai_cache:
            return ai_cache[cache_key]

        ai_limiter.check_and_record(current_user["id"])
        prompt = (
            f"You are an English reading tutor for a {level} CEFR Chinese learner.\n"
            f'Analyze this English sentence: "{payload.sentence}"\n'
            "Return ONLY valid JSON with keys:\n"
            "- translation_zh (string: natural Chinese translation)\n"
            f"- structure (string: Chinese explanation of subject-verb-object and clause structure tailored for {level} level)\n"
            '- phrases (array of objects with keys "text" and "note" in Chinese for 2-4 key idioms/phrases or hard words)'
        )
        parsed = _call_llm_json(prompt, max_tokens=750)
        if not parsed:
            raise HTTPException(status_code=503, detail="AI sentence analysis service unavailable")
        _cache_put(cache_key, parsed)
        return parsed

    @router.post("/ai/translate-sentences")
    async def ai_translate_sentences(
        payload: TranslateSentencesAIRequest,
        current_user: dict = Depends(get_current_user),
    ):
        sentences = [s.strip() for s in payload.sentences if s and s.strip()][:50]
        if not sentences:
            return {"translations": []}
        cache_key = hashlib.sha256(
            ("translate:" + "\n".join(sentences)).encode("utf-8")
        ).hexdigest()
        if cache_key in ai_cache:
            return ai_cache[cache_key]

        ai_limiter.check_and_record(current_user["id"])
        numbered = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))
        prompt = (
            f"Translate the following {len(sentences)} English sentences into natural, concise Simplified Chinese.\n"
            f'Return ONLY valid JSON with a single key "translations" whose value is an array of exactly {len(sentences)} Chinese strings in the exact same order.\n'
            f"Sentences:\n{numbered}"
        )
        parsed = _call_llm_json(prompt, max_tokens=1400)
        if not parsed or not isinstance(parsed.get("translations"), list):
            raise HTTPException(status_code=503, detail="AI translation service unavailable")
        result = {"translations": parsed["translations"]}
        _cache_put(cache_key, result)
        return result

    return router
