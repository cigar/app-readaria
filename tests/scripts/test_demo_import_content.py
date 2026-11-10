"""Unit tests for idempotent and demo-scoped demo content imports."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from psycopg2.extras import Json

from scripts import demo_import_content as importer


pytestmark = pytest.mark.unit


def _article(**overrides):
    article = {
        "demo_id": "demo-article-01",
        "title": "Curated title",
        "url": "https://example.com/articles/1",
        "author": "Curated author",
        "language": "en",
        "published_at": "2026-11-04T08:00:00+00:00",
        "summary": "Curated summary.",
        "excerpt": "Curated excerpt.",
        "source_name": "Demo Source",
    }
    article.update(overrides)
    return article


@pytest.mark.parametrize("invalid_url", ["ftp://example.com/article", "file:///tmp/article"])
def test_validate_input_rejects_non_http_article_urls(invalid_url):
    with pytest.raises(ValueError, match="http/https"):
        importer._validate_input({"articles": [_article(url=invalid_url)], "podcasts": []})


def test_validate_input_rejects_non_http_podcast_story_urls():
    podcast = {
        "demo_id": "demo-podcast-en",
        "title": "Demo podcast",
        "audio_file": "podcast.mp3",
        "stories": [{"title": "Story", "url": "javascript:alert(1)"}],
    }

    with pytest.raises(ValueError, match="http/https"):
        importer._validate_input({"articles": [], "podcasts": [podcast]})


def test_article_summary_upsert_does_not_touch_timestamps_when_unchanged():
    cursor = MagicMock()
    cursor.fetchone.return_value = {"id": 1}

    importer._import_article(cursor, _article(), None)

    summary_call = next(
        call
        for call in cursor.execute.call_args_list
        if "INSERT INTO article_summaries" in call.args[0]
    )
    assert "article_summaries.summary IS DISTINCT FROM EXCLUDED.summary" in summary_call.args[0]


def test_podcast_upsert_returns_existing_id_without_touching_timestamps():
    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        None,  # A no-op DO UPDATE returns no row.
        {"id": 9, "user_id": importer.DEMO_CURATOR_ID},
    ]
    podcast = {
        "demo_id": "demo-podcast-en",
        "title": "Demo podcast",
        "description": "Same description",
        "duration": 100,
        "audio_file": "podcast.mp3",
    }

    podcast_id = importer._ensure_podcast(cursor, podcast)

    assert podcast_id == 9
    upsert_query = cursor.execute.call_args_list[0].args[0]
    assert "IS DISTINCT FROM" in upsert_query
    select_query = cursor.execute.call_args_list[1].args[0]
    assert "SELECT id, user_id FROM podcasts" in select_query


def test_wipe_only_deletes_demo_owned_registry_rows_and_preserves_global_articles():
    cursor = MagicMock()
    cursor.rowcount = 0

    importer._wipe(cursor)

    registry_query = cursor.execute.call_args_list[0].args[0]
    assert "DELETE FROM demo_content_registry" in registry_query
    assert "p.user_id = %s" in registry_query
    assert "ga.source_feed_url LIKE %s" in registry_query
    assert cursor.execute.call_args_list[0].args[1] == (
        importer.DEMO_CURATOR_ID,
        "demo://%",
    )
    assert all(
        "DELETE FROM global_articles" not in call.args[0]
        for call in cursor.execute.call_args_list
    )


@pytest.mark.parametrize(
    "article, expected_content",
    [
        (_article(content="Full curated article text."), "Full curated article text."),
        (_article(), "Curated excerpt."),
    ],
)
def test_global_article_import_uses_full_content_with_excerpt_fallback(
    article, expected_content
):
    cursor = MagicMock()
    cursor.fetchone.return_value = {"id": 41}

    importer._ensure_global_article(cursor, article, "demo://source/demo-source")

    update_call = next(
        call
        for call in cursor.execute.call_args_list
        if call.args[0].lstrip().startswith("UPDATE global_articles")
    )
    assert update_call.args[1]["content"] == expected_content


def test_article_registry_import_writes_language_and_clears_qa(monkeypatch):
    cursor = MagicMock()
    monkeypatch.setattr(
        importer, "_ensure_feed", lambda cursor, source_name: (3, "demo://source/demo-source")
    )
    monkeypatch.setattr(importer, "_ensure_global_article", lambda cursor, article, feed_url: 41)
    monkeypatch.setattr(
        importer, "_ensure_legacy_article", lambda cursor, article, feed_id, feed_url: 42
    )

    importer._import_article(cursor, _article(language="en"), None)

    registry_call = next(
        call
        for call in cursor.execute.call_args_list
        if "INSERT INTO demo_content_registry" in call.args[0]
    )
    query, params = registry_call.args
    assert "language" in query
    assert "language = EXCLUDED.language" in query
    assert "qa_json = '[]'::jsonb" in query
    assert params == ("demo-article-01", 41, None, 0, "en")


def test_podcast_registry_import_writes_language_and_curated_qa(monkeypatch):
    cursor = MagicMock()
    monkeypatch.setattr(importer, "_ensure_podcast", lambda cursor, podcast: 7)
    monkeypatch.setattr(
        importer, "_link_podcast_stories", lambda cursor, podcast_id, stories: None
    )
    qa = [{"question": "What happened?", "answer": "A curated answer."}]
    podcast = {
        "demo_id": "demo-podcast-en",
        "title": "Demo podcast",
        "audio_file": "podcast.mp3",
        "language": "en",
        "qa": qa,
    }

    importer._import_podcast(cursor, podcast)

    query, params = cursor.execute.call_args.args
    assert "INSERT INTO demo_content_registry" in query
    assert "language = EXCLUDED.language" in query
    assert "qa_json = EXCLUDED.qa_json" in query
    assert params[:4] == ("demo-podcast-en", 7, 0, "en")
    assert isinstance(params[4], Json)
    assert params[4].adapted == qa


def test_import_adds_registry_columns_idempotently_before_importing(monkeypatch):
    cursor = MagicMock()
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(importer.psycopg2, "connect", lambda dsn: connection)
    monkeypatch.setattr(importer, "_ensure_curator", lambda cursor: None)

    importer.import_content(
        {"podcasts": [], "articles": []},
        Path("/tmp/demo-content.json"),
        MagicMock(),
        dsn="postgresql://demo",
    )

    queries = [" ".join(call.args[0].split()) for call in cursor.execute.call_args_list]
    assert queries == [
        "ALTER TABLE public.demo_content_registry "
        "ADD COLUMN IF NOT EXISTS language VARCHAR(8) NOT NULL DEFAULT 'zh'",
        "ALTER TABLE public.demo_content_registry "
        "ADD COLUMN IF NOT EXISTS qa_json JSONB NOT NULL DEFAULT '[]'::jsonb",
    ]
