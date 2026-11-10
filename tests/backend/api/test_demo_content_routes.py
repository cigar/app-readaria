"""Unit tests for database-backed public demo content routes."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.api.routes import demo
from scripts import demo_import_content as importer


pytestmark = [pytest.mark.unit, pytest.mark.api]


def _demo_app():
    settings = SimpleNamespace(
        demo_mode=True,
        demo_turnstile_secret_key="",
        demo_daily_interaction_limit=3,
        openai_model="gpt-test",
        openai_base_url="https://api.openai.com/v1",
    )
    app = FastAPI()
    app.include_router(demo.create_demo_router(settings=settings, redis_client=MagicMock()))
    return app


def _registry_content(language=None):
    english_content = "Full curated English article text. " * 30
    chinese_content = "这是经过策划的中文文章全文。" * 40
    content = {
        "podcasts": [
            {
                "share_token": "demo-demo-podcast-en",
                "title": "Daily Podcast English",
                "description": "An English demo podcast.",
                "duration": 395,
                "created_at": "2026-11-05T08:00:00+00:00",
                "qa": [
                    {
                        "question": "What is covered?",
                        "answer": "The main product story.",
                    }
                ],
            },
            {
                "share_token": "demo-demo-podcast-zh",
                "title": "每日播客中文",
                "description": "中文演示播客。",
                "duration": 491,
                "created_at": "2026-11-05T09:00:00+00:00",
                "qa": [{"question": "讲了什么？", "answer": "主要产品故事。"}],
            },
        ],
        "articles": [
            {
                "demo_id": "demo-article-en-301120",
                "title": "An English article",
                "author": "English Author",
                "source_name": "www.theverge.com",
                "summary": "A concise English summary.",
                "excerpt": english_content[:400],
                "content": english_content,
                "audio_url": None,
                "published_at": "2026-11-04T08:00:00+00:00",
                "language": "en",
                "original_url": "https://example.com/articles/en",
            },
            {
                "demo_id": "demo-article-zh-301120",
                "title": "一篇中文文章",
                "author": "中文作者",
                "source_name": "示例来源",
                "summary": "简明的中文摘要。",
                "excerpt": chinese_content[:400],
                "content": chinese_content,
                "audio_url": "/static/demo/audio/article_zh.mp3",
                "published_at": "2026-11-04T09:00:00+00:00",
                "language": "zh",
                "original_url": "https://example.com/articles/zh",
            },
        ],
    }
    if language is not None:
        content["podcasts"] = [
            podcast
            for podcast in content["podcasts"]
            if podcast["share_token"].endswith(f"-{language}")
        ]
        content["articles"] = [
            article for article in content["articles"] if article["language"] == language
        ]
    return content


def _patch_registry(monkeypatch, calls=None):
    def load_registry(settings, language=None):
        if calls is not None:
            calls.append(language)
        return _registry_content(language)

    monkeypatch.setattr(demo, "_load_registry", load_registry, raising=False)


async def _get(app, path):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        return await client.get(path)


async def test_demo_content_defaults_to_english_full_public_content(monkeypatch):
    calls = []
    _patch_registry(monkeypatch, calls)
    app = _demo_app()

    response = await _get(app, "/api/demo/content")

    assert response.status_code == 200
    assert calls == ["en"]
    assert response.json() == _registry_content("en")


async def test_demo_articles_return_chinese_full_content(monkeypatch):
    calls = []
    _patch_registry(monkeypatch, calls)
    app = _demo_app()

    response = await _get(app, "/api/demo/articles?lang=zh")

    assert response.status_code == 200
    assert calls == ["zh"]
    assert response.json() == {"articles": _registry_content("zh")["articles"]}


@pytest.mark.parametrize("language", ["fr", "EN", ""])
async def test_demo_content_rejects_unknown_language(monkeypatch, language):
    loader = MagicMock()
    monkeypatch.setattr(demo, "_load_registry", loader, raising=False)
    app = _demo_app()

    response = await _get(app, f"/api/demo/content?lang={language}")

    assert response.status_code == 400
    loader.assert_not_called()


async def test_demo_article_not_found(monkeypatch):
    monkeypatch.setattr(
        demo,
        "_load_registry",
        lambda settings, language=None: {"podcasts": [], "articles": []},
        raising=False,
    )
    app = _demo_app()

    response = await _get(app, "/api/demo/articles/no-such-id")

    assert response.status_code == 404


async def test_demo_article_list_empty_shape(monkeypatch):
    monkeypatch.setattr(
        demo,
        "_load_registry",
        lambda settings, language=None: {"podcasts": [], "articles": []},
        raising=False,
    )
    app = _demo_app()

    response = await _get(app, "/api/demo/articles")

    assert response.status_code == 200
    assert response.json() == {"articles": []}


async def test_demo_article_detail_returns_same_full_public_object(monkeypatch):
    calls = []
    _patch_registry(monkeypatch, calls)
    app = _demo_app()

    response = await _get(app, "/api/demo/articles/demo-article-en-301120")

    assert response.status_code == 200
    assert calls == [None]
    assert response.json() == _registry_content("en")["articles"][0]
    assert len(response.json()["content"]) > 400
    assert response.json()["excerpt"] == response.json()["content"][:400]
    assert "feed_url" not in response.json()
    assert "user_id" not in response.json()


def test_registry_loader_filters_by_registry_language_and_selects_curated_fields(monkeypatch):
    cursor = MagicMock()
    cursor.fetchall.side_effect = [[], []]
    connection = MagicMock()
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(demo, "_create_demo_connection", lambda settings: connection)

    assert demo._load_registry(object()) == {"podcasts": [], "articles": []}

    podcast_call = cursor.execute.call_args_list[0]
    article_call = cursor.execute.call_args_list[1]
    assert len(podcast_call.args) == 2
    assert len(article_call.args) == 2
    podcast_query, podcast_params = podcast_call.args
    article_query, article_params = article_call.args
    for query in (podcast_query, article_query):
        assert "r.language = %s" in query
    assert podcast_params == ("en",)
    assert article_params[-1] == "en"
    assert "r.qa_json AS qa" in podcast_query
    assert "p.description" in podcast_query
    assert "ga.content AS content" in article_query
    assert "r.language AS language" in article_query


async def test_existing_url_import_replaces_private_content_exposed_by_public_api(monkeypatch):
    curated = {
        "demo_id": "demo-article-01",
        "title": "Curated public title",
        "url": "https://example.com/articles/1",
        "author": "Curated author",
        "language": "en",
        "published_at": "2026-11-04T08:00:00+00:00",
        "summary": "Curated public summary.",
        "excerpt": "Curated public excerpt.",
        "source_name": "Demo Source",
    }
    existing = {
        "id": 41,
        "url": curated["url"],
        "title": "Old private title",
        "author": "Old private author",
        "published_at": "2025-01-01T00:00:00+00:00",
        "content": "Old private content",
        "summary": "Old private summary",
        "source_feed_url": "https://private.example.com/feed",
        "source_type_id": "blog",
        "language": "zh",
        "word_count": 3,
        "reading_time": 1,
    }
    import_cursor = MagicMock()
    import_cursor.fetchone.return_value = existing

    global_id = importer._ensure_global_article(
        import_cursor, curated, "demo://source/demo-source"
    )

    assert global_id == 41
    update_call = next(
        call
        for call in import_cursor.execute.call_args_list
        if call.args[0].lstrip().startswith("UPDATE global_articles")
    )
    public_state = {**existing, **update_call.args[1]}
    assert public_state["source_feed_url"] == "demo://source/demo-source"

    article_row = {
        "demo_id": curated["demo_id"],
        "title": public_state["title"],
        "author": public_state["author"],
        "published_at": public_state["published_at"],
        "language": public_state["language"],
        "original_url": public_state["url"],
        "excerpt": public_state["content"],
        "content": public_state["content"],
        "tts_audio_path": None,
        "source_name": curated["source_name"],
        "summary": public_state["summary"],
    }

    class FakeCursor:
        def __init__(self):
            self.queries = []
            self.query_params = []
            self.rows = []

        def execute(self, query, params=None):
            self.queries.append(query)
            self.query_params.append(params)
            self.rows = [article_row] if "JOIN global_articles" in query else []

        def fetchall(self):
            return self.rows

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    class FakeConnection:
        def __init__(self):
            self.demo_cursor = FakeCursor()

        def cursor(self, cursor_factory=None):
            return self.demo_cursor

        def close(self):
            return None

    connection = FakeConnection()
    monkeypatch.setattr(demo, "_create_demo_connection", lambda settings: connection)
    app = _demo_app()

    response = await _get(app, "/api/demo/articles/demo-article-01")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Curated public title"
    assert body["author"] == "Curated author"
    assert body["summary"] == "Curated public summary."
    assert body["content"] == "Curated public excerpt."
    assert body["excerpt"] == "Curated public excerpt."
    assert "Old private" not in response.text
    article_query_index = next(
        index
        for index, query in enumerate(connection.demo_cursor.queries)
        if "JOIN global_articles" in query
    )
    article_query = connection.demo_cursor.queries[article_query_index]
    article_params = connection.demo_cursor.query_params[article_query_index]
    assert "ga.source_feed_url LIKE %s" in article_query
    assert article_params[-1] == "demo://%"
    assert "uf.feed_url = ga.source_feed_url" in article_query
    assert "demo_feed.feed_url = ga.source_feed_url" in article_query
    assert "demo_ref.user_summary" in article_query
    assert "ga.summary" not in article_query
    assert "article_summaries" not in article_query
