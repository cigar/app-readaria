"""API routes for daily curated foreign & Chinese news topics (6 topics x 10 articles/day)."""

import asyncio
import logging
from datetime import date
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.config.curated_topics import CURATED_TOPICS, list_curated_topics
from backend.services.curated_news_service import CuratedNewsService

logger = logging.getLogger(__name__)


def create_curated_router(
    *,
    db_manager: Any,
    rss_fetcher: Any,
    get_current_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/curated", tags=["curated"])
    service = CuratedNewsService(db_manager=db_manager, rss_fetcher=rss_fetcher)
    refresh_state = {"running": False}

    @router.get("/topics")
    async def get_topics():
        return {"topics": list_curated_topics()}

    @router.get("/daily")
    async def get_daily_curated(
        issue_date: Optional[date] = Query(default=None, alias="date"),
        topic: Optional[str] = Query(default=None),
    ):
        if topic and topic not in CURATED_TOPICS:
            raise HTTPException(status_code=400, detail=f"Unsupported topic: {topic}")
        return service.get_daily_curated(issue_date=issue_date, topic=topic)

    @router.post("/refresh")
    async def refresh_daily_curated(
        issue_date: Optional[date] = Query(default=None, alias="date"),
        topic: Optional[str] = Query(default=None),
        async_mode: bool = Query(default=True),
        current_user: dict = Depends(get_current_user),
    ):
        if topic and topic not in CURATED_TOPICS:
            raise HTTPException(status_code=400, detail=f"Unsupported topic: {topic}")
        topics = [topic] if topic else None

        if not async_mode:
            return await service.refresh_daily_topics(issue_date=issue_date, topics=topics)

        if refresh_state["running"]:
            return {
                "status": "already_refreshing",
                "async": True,
                "topics": topics or list(CURATED_TOPICS.keys()),
            }

        refresh_state["running"] = True

        async def _bg_refresh() -> None:
            try:
                await service.refresh_daily_topics(issue_date=issue_date, topics=topics)
            except Exception as exc:
                logger.warning("Background curated refresh failed: %s", exc)
            finally:
                refresh_state["running"] = False

        asyncio.create_task(_bg_refresh())
        return {
            "status": "refreshing",
            "async": True,
            "topics": topics or list(CURATED_TOPICS.keys()),
        }

    return router
