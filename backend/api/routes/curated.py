"""API routes for daily curated foreign news topics (5 topics x 10 articles/day)."""

from datetime import date
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.config.curated_topics import CURATED_TOPICS, list_curated_topics
from backend.services.curated_news_service import CuratedNewsService


def create_curated_router(
    *,
    db_manager: Any,
    rss_fetcher: Any,
    get_current_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/curated", tags=["curated"])
    service = CuratedNewsService(db_manager=db_manager, rss_fetcher=rss_fetcher)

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
        current_user: dict = Depends(get_current_user),
    ):
        if topic and topic not in CURATED_TOPICS:
            raise HTTPException(status_code=400, detail=f"Unsupported topic: {topic}")
        topics = [topic] if topic else None
        return await service.refresh_daily_topics(issue_date=issue_date, topics=topics)

    return router
