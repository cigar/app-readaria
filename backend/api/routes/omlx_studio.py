"""API routes for oMLX Multi-Model Studio:
- POST /api/v1/omlx/dialogue-podcast      (NotebookLM-style 2-host podcast)
- GET  /api/v1/omlx/dialogue-audio/{key}  (Stream generated dialogue MP3)
- POST /api/v1/omlx/shadowing-score       (ciga-asr shadowing pronunciation score)
- POST /api/v1/omlx/bilingual-lesson      (ciga-tts bilingual eyes-closed audio lesson)
- POST /api/v1/omlx/semantic-search       (ciga-embedding + ciga-rerank cross-lingual search)
- POST /api/v1/omlx/vision-import         (ciga-vision photo/screenshot to study text)
"""

from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend.services.omlx_studio_service import OMLXStudioService


class DialoguePodcastRequest(BaseModel):
    article_id: Optional[int] = None
    title: Optional[str] = None
    text: Optional[str] = None
    reading_level: str = "B2"
    lang: Optional[str] = None


class DialogueAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    podcast_title: str = "BlinkCast Dialogue"
    turns: list = Field(default_factory=list)
    reading_level: str = "B2"


class StudyActivityRequest(BaseModel):
    activity_type: str = "listen"  # listen | study | vocab | shadowing
    count: int = Field(default=1, ge=1, le=50)


class BilingualLessonRequest(BaseModel):
    sentence: str = Field(..., min_length=1, max_length=1500)
    translation_zh: str = ""
    grammar_structure: str = ""
    voice: str = "serena"


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=300)
    top_k: int = Field(default=10, ge=1, le=25)


class TranslateParagraphsRequest(BaseModel):
    paragraphs: list[str] = Field(..., min_length=1, max_length=25)
    target_lang: str = "zh"


def create_omlx_studio_router(
    *,
    db_manager: Any,
    speech_service: Any,
    get_current_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/omlx", tags=["omlx-studio"])
    studio = OMLXStudioService(speech_service=speech_service)

    @router.post("/dialogue-podcast")
    async def create_dialogue_podcast(
        payload: DialoguePodcastRequest,
        current_user: dict = Depends(get_current_user),
    ):
        title = (payload.title or "").strip()
        text = (payload.text or "").strip()
        if payload.article_id and not text:
            with db_manager.connection_scope():
                with db_manager.pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT title, content, summary FROM global_articles WHERE id = %s",
                        (payload.article_id,),
                    )
                    row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Article not found")
            title = title or (row[0] or "Daily Curated")
            text = (row[1] or row[2] or row[0] or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Either article_id or text is required")

        try:
            return await studio.generate_dialogue_podcast(
                title=title or "BlinkCast Dialogue",
                text=text,
                reading_level=payload.reading_level,
                lang=payload.lang,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"双人播客生成失败: {exc}")

    @router.get("/dialogue-audio/{cache_key}")
    async def stream_dialogue_audio(cache_key: str):
        safe_key = "".join(c for c in cache_key if c.isalnum() or c in ("_", "-"))
        audio_file = Path("audio_cache/dialogue") / f"{safe_key}.mp3"
        if not audio_file.exists():
            raise HTTPException(status_code=404, detail="Dialogue audio not found")
        return FileResponse(path=str(audio_file), media_type="audio/mpeg", filename=audio_file.name)

    @router.post("/dialogue-script")
    async def create_dialogue_script_fast(
        payload: DialoguePodcastRequest,
        current_user: dict = Depends(get_current_user),
    ):
        title = (payload.title or "").strip()
        text = (payload.text or "").strip()
        if payload.article_id and not text:
            with db_manager.connection_scope():
                with db_manager.pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT title, content, summary FROM global_articles WHERE id = %s",
                        (payload.article_id,),
                    )
                    row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Article not found")
            title = title or (row[0] or "Daily Curated")
            text = (row[1] or row[2] or row[0] or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Either article_id or text is required")
        try:
            return await studio.generate_dialogue_script_only(
                title=title or "BlinkCast Dialogue",
                text=text,
                reading_level=payload.reading_level,
                lang=payload.lang,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"双人播客脚本生成失败: {exc}")

    @router.get("/morning-briefing")
    async def get_morning_briefing(
        issue_date: Optional[str] = None,
        lang: str = "en",
        source: str = "curated",
        current_user: dict = Depends(get_current_user),
    ):
        cached = studio.get_cached_morning_briefing(
            issue_date, lang=lang, source=source, user_id=str(current_user["id"])
        )
        if cached:
            return {"ready": True, "briefing": cached}
        return {"ready": False, "briefing": None}

    @router.post("/morning-briefing/generate")
    async def generate_morning_briefing(
        issue_date: Optional[str] = None,
        lang: str = "en",
        source: str = "curated",
        current_user: dict = Depends(get_current_user),
    ):
        try:
            briefing = await studio.generate_daily_morning_briefing(
                db_manager=db_manager,
                issue_date=issue_date,
                lang=lang,
                source=source,
                user_id=str(current_user["id"]),
            )
            return {"ready": True, "briefing": briefing}
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"每日早报生成失败: {exc}")

    @router.post("/translate-paragraphs")
    async def translate_paragraphs(
        payload: TranslateParagraphsRequest,
        current_user: dict = Depends(get_current_user),
    ):
        from backend.nlp.openai_client import call_llm_json

        cleaned = [str(p or "").strip()[:1200] for p in payload.paragraphs[:25] if str(p or "").strip()]
        if not cleaned:
            return {"translations": []}
        target = "Simplified Chinese" if str(payload.target_lang).lower().startswith("zh") else "natural English"
        indexed = "\n".join(f"[{i}] {p}" for i, p in enumerate(cleaned))
        prompt = (
            f"Translate each numbered paragraph below into fluent, accurate {target}.\n"
            f"{indexed}\n\n"
            'Return ONLY valid JSON: {"translations": ["translation 0", "translation 1", ...]} with the exact same count and order.'
        )
        parsed = call_llm_json(prompt, max_tokens=2600, temperature=0.2)
        translations = parsed.get("translations") if isinstance(parsed, dict) else None
        if not isinstance(translations, list):
            raise HTTPException(status_code=503, detail="段落翻译暂时不可用，请稍后重试")
        return {"translations": [str(x or "").strip() for x in translations[: len(cleaned)]]}

    def _ensure_study_log_table() -> None:
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_study_daily_logs (
                        user_id TEXT NOT NULL,
                        study_date DATE NOT NULL,
                        actions_count INTEGER NOT NULL DEFAULT 0,
                        articles_listened INTEGER NOT NULL DEFAULT 0,
                        vocab_reviewed INTEGER NOT NULL DEFAULT 0,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        PRIMARY KEY (user_id, study_date)
                    )
                    """
                )
                db_manager.pg_conn.commit()

    @router.post("/study-activity")
    async def record_study_activity(
        payload: StudyActivityRequest,
        current_user: dict = Depends(get_current_user),
    ):
        from datetime import date

        _ensure_study_log_table()
        today = date.today().isoformat()
        uid = str(current_user["id"])
        inc_listen = payload.count if payload.activity_type == "listen" else 0
        inc_vocab = payload.count if payload.activity_type == "vocab" else 0
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO user_study_daily_logs (user_id, study_date, actions_count, articles_listened, vocab_reviewed)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (user_id, study_date) DO UPDATE SET
                        actions_count = user_study_daily_logs.actions_count + EXCLUDED.actions_count,
                        articles_listened = user_study_daily_logs.articles_listened + EXCLUDED.articles_listened,
                        vocab_reviewed = user_study_daily_logs.vocab_reviewed + EXCLUDED.vocab_reviewed,
                        updated_at = NOW()
                    """,
                    (uid, today, payload.count, inc_listen, inc_vocab),
                )
                db_manager.pg_conn.commit()
        return {"ok": True, "study_date": today}

    @router.get("/study-stats")
    async def get_study_stats(current_user: dict = Depends(get_current_user)):
        from datetime import date, timedelta

        _ensure_study_log_table()
        uid = str(current_user["id"])
        today = date.today()
        start_day = today - timedelta(days=6)
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT study_date, actions_count, articles_listened, vocab_reviewed
                    FROM user_study_daily_logs
                    WHERE user_id = %s AND study_date >= %s
                    ORDER BY study_date ASC
                    """,
                    (uid, (today - timedelta(days=30)).isoformat()),
                )
                rows = cur.fetchall()
                cur.execute(
                    "SELECT COUNT(*) FROM user_vocab_items WHERE user_id = %s AND mastery_level >= 3",
                    (uid,),
                )
                mastered_count = int((cur.fetchone() or [0])[0])

        by_day = {str(r[0]): {"actions": int(r[1]), "listened": int(r[2]), "vocab": int(r[3])} for r in rows}

        # Compute streak (consecutive active days ending today or yesterday)
        streak = 0
        cursor = today
        if cursor.isoformat() not in by_day:
            cursor = today - timedelta(days=1)
        while cursor.isoformat() in by_day and by_day[cursor.isoformat()]["actions"] > 0:
            streak += 1
            cursor -= timedelta(days=1)

        heatmap_7d = []
        for offset in range(7):
            d = (start_day + timedelta(days=offset)).isoformat()
            info = by_day.get(d, {"actions": 0, "listened": 0, "vocab": 0})
            heatmap_7d.append({"date": d, "actions": info["actions"], "listened": info["listened"], "vocab": info["vocab"]})

        today_info = by_day.get(today.isoformat(), {"actions": 0, "listened": 0, "vocab": 0})
        return {
            "streak_days": streak,
            "mastered_vocab": mastered_count,
            "today_actions": today_info["actions"],
            "today_listened": today_info["listened"],
            "today_vocab": today_info["vocab"],
            "heatmap_7d": heatmap_7d,
        }

    @router.post("/dialogue-ask")
    async def ask_dialogue_host(
        payload: DialogueAskRequest,
        current_user: dict = Depends(get_current_user),
    ):
        try:
            return await studio.answer_dialogue_question(
                question=payload.question,
                podcast_title=payload.podcast_title,
                turns=payload.turns,
                reading_level=payload.reading_level,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"主播答疑失败: {exc}")

    @router.post("/shadowing-score")
    async def shadowing_score(
        reference_text: str = Form(...),
        file: UploadFile = File(...),
        current_user: dict = Depends(get_current_user),
    ):
        audio_bytes = await file.read()
        if not audio_bytes or len(audio_bytes) < 200:
            raise HTTPException(status_code=400, detail="录音文件为空或过短")
        if len(audio_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="录音文件超过 15MB 限制")
        try:
            return await studio.score_shadowing(
                audio_bytes=audio_bytes,
                filename=file.filename or "recording.webm",
                content_type=file.content_type or "audio/webm",
                reference_text=reference_text,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"跟读识别服务暂不可用: {exc}")

    @router.post("/bilingual-lesson")
    async def bilingual_lesson_audio(
        payload: BilingualLessonRequest,
        current_user: dict = Depends(get_current_user),
    ):
        try:
            mp3 = await studio.synthesize_bilingual_lesson(
                sentence=payload.sentence,
                translation_zh=payload.translation_zh,
                grammar_structure=payload.grammar_structure,
                voice=payload.voice,
            )
            return Response(content=mp3, media_type="audio/mpeg")
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"双语精讲语音生成失败: {exc}")

    @router.post("/semantic-search")
    async def semantic_search(
        payload: SemanticSearchRequest,
        current_user: dict = Depends(get_current_user),
    ):
        docs = []
        with db_manager.connection_scope():
            with db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, title, summary, feed_name, published_at
                    FROM global_articles
                    ORDER BY published_at DESC NULLS LAST, id DESC
                    LIMIT 120
                    """
                )
                for row in cur.fetchall():
                    title_s = row[1] or ""
                    summary_s = (row[2] or "")[:400]
                    docs.append(
                        {
                            "type": "article",
                            "id": row[0],
                            "title": title_s,
                            "summary": summary_s,
                            "source": row[3] or "Curated",
                            "search_text": f"{title_s}. {summary_s}",
                        }
                    )
                cur.execute(
                    """
                    SELECT id, word, definition_zh, context_sentence, cefr_level
                    FROM user_vocab_items
                    WHERE user_id = %s
                    ORDER BY id DESC
                    LIMIT 80
                    """,
                    (current_user["id"],),
                )
                for row in cur.fetchall():
                    docs.append(
                        {
                            "type": "vocab",
                            "id": row[0],
                            "title": row[1] or "",
                            "summary": f"{row[2] or ''} — {row[3] or ''}".strip(" —"),
                            "source": f"生词本 · {row[4] or 'B1'}",
                            "search_text": f"{row[1] or ''} {row[2] or ''} {row[3] or ''}",
                        }
                    )

        ranked = await studio.semantic_rerank(
            query=payload.query,
            documents=docs,
            top_k=payload.top_k,
        )
        return {"query": payload.query, "results": ranked}

    @router.post("/vision-import")
    async def vision_import(
        file: UploadFile = File(...),
        current_user: dict = Depends(get_current_user),
    ):
        image_bytes = await file.read()
        if not image_bytes or len(image_bytes) < 100:
            raise HTTPException(status_code=400, detail="请上传有效的图片文件")
        if len(image_bytes) > 12 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="图片大小不能超过 12MB")
        try:
            return await studio.extract_text_from_image(
                image_bytes=image_bytes,
                mime_type=file.content_type or "image/jpeg",
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"拍照识图导入失败: {exc}")

    return router
