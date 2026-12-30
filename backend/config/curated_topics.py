"""Curated daily foreign news topics and starter RSS sources."""

from typing import Dict, List, TypedDict


class CuratedFeedSource(TypedDict):
    feed_name: str
    feed_url: str
    language: str


class CuratedTopicDef(TypedDict):
    id: str
    name_zh: str
    name_en: str
    description: str
    daily_limit: int
    sources: List[CuratedFeedSource]


CURATED_TOPICS: Dict[str, CuratedTopicDef] = {
    "china": {
        "id": "china",
        "name_zh": "中文精选",
        "name_en": "Chinese",
        "description": "中文深度科技、数字生活与商业评论精选，支持原生中文语音播报与双人播客",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "少数派",
                "feed_url": "https://sspai.com/feed",
                "language": "zh",
            },
            {
                "feed_name": "阮一峰的网络日志",
                "feed_url": "https://www.ruanyifeng.com/blog/atom.xml",
                "language": "zh",
            },
            {
                "feed_name": "36氪",
                "feed_url": "https://36kr.com/feed",
                "language": "zh",
            },
        ],
    },
    "tech": {
        "id": "tech",
        "name_zh": "科技",
        "name_en": "Technology",
        "description": "AI, software engineering, startups, and consumer tech",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "Ars Technica",
                "feed_url": "https://feeds.arstechnica.com/arstechnica/index",
                "language": "en",
            },
            {
                "feed_name": "The Verge",
                "feed_url": "https://www.theverge.com/rss/index.xml",
                "language": "en",
            },
            {
                "feed_name": "TechCrunch",
                "feed_url": "https://techcrunch.com/feed/",
                "language": "en",
            },
        ],
    },
    "finance": {
        "id": "finance",
        "name_zh": "财经",
        "name_en": "Finance",
        "description": "Global markets, macroeconomics, and business",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "CNBC Top News",
                "feed_url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
                "language": "en",
            },
            {
                "feed_name": "Yahoo Finance",
                "feed_url": "https://finance.yahoo.com/news/rssindex",
                "language": "en",
            },
            {
                "feed_name": "Investing.com News",
                "feed_url": "https://www.investing.com/rss/news.rss",
                "language": "en",
            },
        ],
    },
    "sports": {
        "id": "sports",
        "name_zh": "体育",
        "name_en": "Sports",
        "description": "Football, basketball, tennis, and global sports",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "Sky Sports",
                "feed_url": "https://www.skysports.com/rss/12040",
                "language": "en",
            },
            {
                "feed_name": "CBS Sports",
                "feed_url": "https://www.cbssports.com/rss/headlines/",
                "language": "en",
            },
        ],
    },
    "lifestyle": {
        "id": "lifestyle",
        "name_zh": "生活",
        "name_en": "Lifestyle",
        "description": "Culture, health, productivity, and modern living",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "Lifehacker",
                "feed_url": "https://lifehacker.com/feed/rss",
                "language": "en",
            },
            {
                "feed_name": "NPR Arts & Life",
                "feed_url": "https://feeds.npr.org/1008/rss.xml",
                "language": "en",
            },
            {
                "feed_name": "The Guardian Lifestyle",
                "feed_url": "https://www.theguardian.com/lifeandstyle/rss",
                "language": "en",
            },
        ],
    },
    "travel": {
        "id": "travel",
        "name_zh": "旅行",
        "name_en": "Travel",
        "description": "Destinations, travel guides, and cultural exploration",
        "daily_limit": 10,
        "sources": [
            {
                "feed_name": "Nomadic Matt",
                "feed_url": "https://www.nomadicmatt.com/feed/",
                "language": "en",
            },
            {
                "feed_name": "Condé Nast Traveler",
                "feed_url": "https://www.cntraveler.com/feed/rss",
                "language": "en",
            },
        ],
    },
}


def list_curated_topics() -> List[Dict]:
    """Return metadata for all curated topics without internal feed lists."""
    return [
        {
            "id": topic["id"],
            "name_zh": topic["name_zh"],
            "name_en": topic["name_en"],
            "description": topic["description"],
            "daily_limit": topic["daily_limit"],
        }
        for topic in CURATED_TOPICS.values()
    ]
