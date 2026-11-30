import calendar
import html
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

import feedparser
import requests

from state import PosterState

logger = logging.getLogger(__name__)

# Free, keyless RSS/Atom feeds covering AI releases, tools, and research.
FEEDS = {
    "Hacker News": "https://hnrss.org/newest?points=75&q=AI+OR+LLM+OR+GPT+OR+model",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
    "Microsoft Research": "https://www.microsoft.com/en-us/research/feed/",
    "NVIDIA Developer": "https://developer.nvidia.com/blog/feed",
    "AWS Machine Learning": "https://aws.amazon.com/blogs/machine-learning/feed/",
    "GitHub Blog (AI/ML)": "https://github.blog/ai-and-ml/feed/",
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "MIT Technology Review AI": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
    "MarkTechPost": "https://www.marktechpost.com/feed/",
    "Simon Willison": "https://simonwillison.net/atom/everything/",
}

LOOKBACK_HOURS = 72
MAX_PER_FEED = 10
SNIPPET_CHARS = 400
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; daily-dispatch/1.0)"}
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str) -> str:
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    text = " ".join(text.split())
    return text[:SNIPPET_CHARS]


def _fetch_feed(source: str, url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=20)
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)
    except Exception:
        logger.warning("Feed failed: %s (%s)", source, url, exc_info=True)
        return []

    cutoff = time.time() - LOOKBACK_HOURS * 3600
    articles = []
    for entry in feed.entries:
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if not published or calendar.timegm(published) < cutoff:
            continue
        link = entry.get("link")
        title = (entry.get("title") or "").strip()
        if not link or not title:
            continue
        articles.append(
            {
                "title": title,
                "url": link,
                "snippet": f"[{source}, {time.strftime('%Y-%m-%d', published)}] "
                + _clean(entry.get("summary", "")),
                "published": calendar.timegm(published),
            }
        )
    articles.sort(key=lambda a: a["published"], reverse=True)
    return articles[:MAX_PER_FEED]


def fetch_all_news(state: PosterState) -> dict:
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        batches = pool.map(lambda item: _fetch_feed(*item), FEEDS.items())

    seen: set[str] = set()
    articles: list[dict] = []
    for batch in batches:
        for article in batch:
            if article["url"] in seen:
                continue
            seen.add(article["url"])
            articles.append(article)

    articles.sort(key=lambda a: a["published"], reverse=True)
    logger.info(
        "Fetched %d articles from the last %dh across %d feeds.",
        len(articles), LOOKBACK_HOURS, len(FEEDS),
    )
    return {"news_results": articles}
