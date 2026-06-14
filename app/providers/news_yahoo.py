from __future__ import annotations

from datetime import datetime, timezone

import yfinance as yf

from app.logging_conf import get_logger
from app.providers.base import NewsArticle, NewsProvider, stable_article_id
from app.providers.http import TTLCache, run_blocking, with_retries

logger = get_logger(__name__)


class NewsYahooProvider(NewsProvider):
    name = "yahoo"

    def __init__(self, *, retries: int = 3, cache_ttl: float = 120.0) -> None:
        self._retries = retries
        self._cache: TTLCache = TTLCache(cache_ttl)

    async def get_news(self, ticker: str, since: datetime) -> list[NewsArticle]:
        cached = self._cache.get(ticker)
        if cached is None:
            try:
                raw_items = await with_retries(
                    lambda: run_blocking(self._fetch_raw, ticker),
                    retries=self._retries,
                )
            except Exception:
                logger.warning("yahoo_news_failed", extra={"ticker": ticker})
                return []
            cached = []
            for item in raw_items:
                article = self._parse(item, ticker)
                if article is not None:
                    cached.append(article)
            self._cache.set(ticker, cached)
        fresh = [a for a in cached if a.published_at >= since]
        fresh.sort(key=lambda a: a.published_at, reverse=True)
        seen: set[str] = set()
        deduped: list[NewsArticle] = []
        for article in fresh:
            if article.id in seen:
                continue
            seen.add(article.id)
            deduped.append(article)
        return deduped

    @staticmethod
    def _fetch_raw(ticker: str):
        items = yf.Ticker(ticker).news
        return items or []

    def _parse(self, item, ticker: str) -> NewsArticle | None:
        if not isinstance(item, dict):
            return None
        content = item.get("content")
        if isinstance(content, dict):
            title = content.get("title")
            url = self._nested_url(content)
            publisher = self._nested_publisher(content)
            summary = content.get("summary") or content.get("description")
            published_at = self._parse_time(content.get("pubDate") or content.get("displayTime"))
            raw_id = item.get("id") or content.get("id")
        else:
            title = item.get("title")
            url = item.get("link")
            publisher = item.get("publisher")
            summary = item.get("summary")
            published_at = self._parse_time(item.get("providerPublishTime"))
            raw_id = item.get("uuid")
        if not title:
            return None
        article_id = str(raw_id) if raw_id else stable_article_id(url, title)
        return NewsArticle(
            id=article_id,
            ticker=ticker,
            title=str(title),
            url=(str(url) if url else None),
            publisher=(str(publisher) if publisher else None),
            summary=(str(summary) if summary else None),
            published_at=published_at,
        )

    @staticmethod
    def _nested_url(content: dict) -> str | None:
        for key in ("canonicalUrl", "clickThroughUrl"):
            block = content.get(key)
            if isinstance(block, dict) and block.get("url"):
                return block["url"]
        link = content.get("link")
        return link if isinstance(link, str) else None

    @staticmethod
    def _nested_publisher(content: dict) -> str | None:
        provider = content.get("provider")
        if isinstance(provider, dict):
            name = provider.get("displayName") or provider.get("name")
            if name:
                return str(name)
        return None

    @staticmethod
    def _parse_time(value) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(float(value), tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                return datetime.now(timezone.utc)
        if isinstance(value, str):
            text = value.strip()
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            try:
                parsed = datetime.fromisoformat(text)
            except ValueError:
                return datetime.now(timezone.utc)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        return datetime.now(timezone.utc)
