"""Daily curated foreign news service (5 topics x 10 articles/day)."""

from datetime import date, datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional

try:
    import httpx
    from bs4 import BeautifulSoup
except ImportError:
    httpx = None
    BeautifulSoup = None

from backend.config.curated_topics import CURATED_TOPICS, list_curated_topics
from backend.utils.url import generate_content_hash, normalize_url

logger = logging.getLogger(__name__)


async def enrich_short_article_content(article: Dict[str, Any], min_words: int = 120) -> Dict[str, Any]:
    """Fetch clean paragraph text from the article URL when RSS only provides a short summary."""
    if httpx is None or BeautifulSoup is None:
        return article
    existing = _strip_html(article.get("content") or article.get("summary") or "")
    if _count_effective_words(existing) >= min_words:
        return article

    url = article.get("normalized_url") or article.get("link") or article.get("url")
    if not url or not str(url).startswith(("http://", "https://")):
        return article

    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; ReadariaBot/1.0)"}
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code >= 400 or "text/html" not in resp.headers.get("content-type", ""):
                return article
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
                tag.decompose()
            root = soup.find("article") or soup.find("main") or soup.body
            if not root:
                return article
            paragraphs = [
                re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
                for p in root.find_all("p")
            ]
            substantive = [p for p in paragraphs if len(p) >= 45]
            extracted = "\n\n".join(substantive[:20])
            if _count_effective_words(extracted) > _count_effective_words(existing):
                updated = dict(article)
                updated["content"] = extracted
                return updated
    except Exception as exc:
        logger.debug("Full-text enrichment skipped for %s: %s", url, exc)
    return article


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", text).strip()


def _count_effective_words(text: str) -> int:
    """Count English words + CJK characters so Chinese articles are scored accurately."""
    if not text:
        return 0
    en_words = len(re.findall(r"[A-Za-z0-9]+", text))
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return en_words + cjk_chars


def _normalize_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (title or "").lower()).strip()


def score_curated_article(article: Dict[str, Any], now: Optional[datetime] = None) -> float:
    """Score an article for daily English/Chinese reading curation.

    Favors well-formed articles between 300 and 2500 words/chars,
    with a summary/content body and recent publication timestamp.
    """
    now = now or datetime.now(timezone.utc)
    plain = _strip_html(article.get("content") or article.get("summary") or "")
    words = _count_effective_words(plain)
    if words < 12:
        return -1.0

    # Length score (0..40)
    if 300 <= words <= 2500:
        length_score = 40.0
    elif 150 <= words < 300:
        length_score = 25.0
    elif words > 2500:
        length_score = 30.0
    else:
        length_score = 10.0

    # Recency score (0..40)
    recency_score = 20.0
    published = article.get("published") or article.get("published_at")
    if isinstance(published, datetime):
        pub_dt = published if published.tzinfo else published.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - pub_dt).total_seconds() / 3600.0)
        recency_score = max(0.0, 40.0 - min(age_hours, 40.0))

    # Metadata completeness (0..20)
    meta_score = 0.0
    if article.get("summary"):
        meta_score += 10.0
    if article.get("cover_image"):
        meta_score += 5.0
    if article.get("author"):
        meta_score += 5.0

    return round(length_score + recency_score + meta_score, 2)


def select_top_articles(articles: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    """Deduplicate, filter, and return top `limit` curated articles."""
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    scored: List[tuple[float, Dict[str, Any]]] = []

    for article in articles:
        url = normalize_url(article.get("link") or article.get("url") or "")
        title = (article.get("title") or "").strip()
        title_key = _normalize_title_key(title)
        if not url or not title_key:
            continue
        if url in seen_urls or title_key in seen_titles:
            continue

        score = score_curated_article(article)
        if score < 0:
            continue

        seen_urls.add(url)
        seen_titles.add(title_key)
        enriched = dict(article)
        enriched["normalized_url"] = url
        enriched["quality_score"] = score
        scored.append((score, enriched))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


class CuratedNewsService:
    """Fetches, curates (10/topic/day), and queries daily foreign news."""

    def __init__(self, db_manager: Any, rss_fetcher: Any):
        self.db_manager = db_manager
        self.rss_fetcher = rss_fetcher

    def _upsert_global_article(self, cur: Any, article: Dict[str, Any], source_name: str) -> int:
        norm_url = article.get("normalized_url") or normalize_url(
            article.get("link") or article.get("url") or ""
        )
        content = article.get("content") or article.get("summary") or ""
        content_hash = generate_content_hash(content, norm_url)
        plain = _strip_html(content)
        word_count = article.get("word_count") or _count_effective_words(plain)
        reading_time = article.get("reading_time") or max(1, round(word_count / 240))

        cur.execute("SELECT id FROM source_types WHERE name = 'rss'")
        st_row = cur.fetchone()
        if st_row:
            source_type_id = st_row[0]
        else:
            cur.execute("INSERT INTO source_types (name) VALUES ('rss') ON CONFLICT (name) DO NOTHING RETURNING id")
            created = cur.fetchone()
            if created:
                source_type_id = created[0]
            else:
                cur.execute("SELECT id FROM source_types WHERE name = 'rss'")
                source_type_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO global_articles (
                url, content_hash, title, author, published_at,
                content, summary, source_feed_url, source_type_id,
                word_count, reading_time, cover_image, language
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (url) DO UPDATE SET
                content_hash = EXCLUDED.content_hash,
                title = EXCLUDED.title,
                author = EXCLUDED.author,
                published_at = EXCLUDED.published_at,
                content = EXCLUDED.content,
                summary = CASE
                    WHEN EXCLUDED.summary IS NOT NULL AND EXCLUDED.summary != ''
                    THEN EXCLUDED.summary
                    ELSE global_articles.summary
                END,
                source_feed_url = EXCLUDED.source_feed_url,
                word_count = EXCLUDED.word_count,
                reading_time = EXCLUDED.reading_time,
                cover_image = EXCLUDED.cover_image,
                language = EXCLUDED.language,
                last_updated_at = CURRENT_TIMESTAMP
            RETURNING id
            """,
            (
                norm_url,
                content_hash,
                article.get("title", "Untitled"),
                article.get("author"),
                article.get("published") or article.get("published_at"),
                content,
                article.get("summary"),
                article.get("source") or source_name,
                source_type_id,
                word_count,
                reading_time,
                article.get("cover_image"),
                article.get("language") or ("zh" if len(re.findall(r"[\u4e00-\u9fff]", f"{article.get('title', '')} {plain[:200]}")) >= 4 else "en"),
            ),
        )
        return int(cur.fetchone()[0])

    async def refresh_daily_topics(
        self,
        issue_date: Optional[date] = None,
        topics: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Fetch curated sources and store top 10 articles per topic for `issue_date`."""
        target_date = issue_date or datetime.now(timezone.utc).date()
        target_topics = topics or list(CURATED_TOPICS.keys())
        summary: Dict[str, Any] = {"issue_date": target_date.isoformat(), "topics": {}}

        for topic_id in target_topics:
            topic_def = CURATED_TOPICS.get(topic_id)
            if not topic_def:
                continue

            feed_urls = [src["feed_url"] for src in topic_def["sources"]]
            raw_articles: List[Dict[str, Any]] = []
            try:
                raw_articles = await self.rss_fetcher.fetch_multiple_feeds(feed_urls)
            except Exception as exc:
                logger.warning("Curated topic %s fetch failed: %s", topic_id, exc)

            selected = select_top_articles(raw_articles, limit=topic_def["daily_limit"])
            enriched_selected: List[Dict[str, Any]] = []
            for art in selected:
                enriched_selected.append(await enrich_short_article_content(art))
            selected = enriched_selected
            stored_count = 0

            with self.db_manager.connection_scope():
                with self.db_manager.pg_conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM daily_curated_issues WHERE issue_date = %s AND topic = %s",
                        (target_date, topic_id),
                    )
                    for rank, art in enumerate(selected, start=1):
                        article_id = self._upsert_global_article(
                            cur, art, source_name=topic_def["name_en"]
                        )
                        cur.execute(
                            """
                            INSERT INTO daily_curated_issues
                                (issue_date, topic, article_id, rank, quality_score)
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (issue_date, topic, article_id) DO UPDATE SET
                                rank = EXCLUDED.rank,
                                quality_score = EXCLUDED.quality_score
                            """,
                            (target_date, topic_id, article_id, rank, art.get("quality_score", 0.0)),
                        )
                        stored_count += 1
                    self.db_manager.pg_conn.commit()

            summary["topics"][topic_id] = stored_count
            logger.info("Curated %d articles for topic=%s date=%s", stored_count, topic_id, target_date)

        return summary

    def get_daily_curated(
        self,
        issue_date: Optional[date] = None,
        topic: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return curated articles grouped by topic (falls back to latest available date)."""
        target_date = issue_date or datetime.now(timezone.utc).date()

        with self.db_manager.connection_scope():
            with self.db_manager.pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT MAX(issue_date) FROM daily_curated_issues WHERE issue_date <= %s",
                    (target_date,),
                )
                row = cur.fetchone()
                resolved_date = row[0] if row and row[0] else target_date

                params: List[Any] = [resolved_date]
                topic_filter = ""
                if topic:
                    topic_filter = "AND d.topic = %s"
                    params.append(topic)

                cur.execute(
                    f"""
                    SELECT
                        d.topic,
                        d.rank,
                        d.quality_score,
                        g.id,
                        g.title,
                        g.url,
                        g.author,
                        g.published_at,
                        g.summary,
                        g.content,
                        g.source_feed_url,
                        g.word_count,
                        g.reading_time,
                        g.cover_image,
                        g.language
                    FROM daily_curated_issues d
                    JOIN global_articles g ON g.id = d.article_id
                    WHERE d.issue_date = %s {topic_filter}
                    ORDER BY d.topic ASC, d.rank ASC
                    """,
                    tuple(params),
                )
                rows = cur.fetchall()

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            t_id = r[0]
            grouped.setdefault(t_id, []).append(
                {
                    "topic": t_id,
                    "rank": r[1],
                    "quality_score": r[2],
                    "id": r[3],
                    "title": r[4],
                    "url": r[5],
                    "author": r[6],
                    "published_at": r[7].isoformat() if r[7] else None,
                    "summary": r[8],
                    "content": r[9],
                    "source": r[10],
                    "word_count": r[11],
                    "reading_time": r[12],
                    "cover_image": r[13],
                    "language": r[14],
                }
            )

        return {
            "issue_date": resolved_date.isoformat() if isinstance(resolved_date, date) else str(resolved_date),
            "topics": list_curated_topics(),
            "articles_by_topic": grouped,
        }
