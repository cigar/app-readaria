"""API routes for English level test, vocabulary notebook (SRS), and grammar analysis."""

from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.services.learning_engine import (
    LEVEL_TEST_QUESTIONS,
    LearningEngine,
    evaluate_level_test,
    extract_level_highlights,
)
from backend.services.sentence_tts_service import split_article_sentences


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


def create_learning_router(
    *,
    db_manager: Any,
    get_current_user: Callable[..., Any],
    openai_client: Any = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/learning", tags=["learning"])
    engine = LearningEngine(db_manager=db_manager, openai_client=openai_client)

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

    return router
