from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.logging_conf import get_logger
from app.providers.base import NewsArticle, NewsProvider, stable_article_id
from app.providers.http import with_retries

logger = get_logger(__name__)


class FinnhubNewsProvider(NewsProvider):
    name = "finnhub"
    base_url = "https://finnhub.io/api/v1"

    def __init__(self, api_key: str, *, timeout: float = 15.0, retries: int = 3) -> None:
        self._api_key = (api_key or "").strip()
        self._timeout = timeout
        self._retries = retries
        self._client: httpx.AsyncClient | None = None

    @property
    def available(self) -> bool:
        return bool(self._api_key)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def get_news(self, ticker: str, since: datetime) -> list[NewsArticle]:
        if not self.available:
            return []
        client = await self._get_client()
        params = {
            "symbol": ticker,
            "from": since.date().isoformat(),
            "to": datetime.now(timezone.utc).date().isoformat(),
            "token": self._api_key,
        }

        async def call():
            response = await client.get(f"{self.base_url}/company-news", params=params)
            response.raise_for_status()
            return response.json()

        try:
            data = await with_retries(call, retries=self._retries)
        except Exception:
            logger.warning("finnhub_news_failed", extra={"ticker": ticker})
            return []

        articles: list[NewsArticle] = []
        seen: set[str] = set()
        for item in data or []:
            if not isinstance(item, dict):
                continue
            epoch = item.get("datetime")
            if epoch:
                try:
                    published_at = datetime.fromtimestamp(float(epoch), tz=timezone.utc)
                except (OverflowError, OSError, ValueError):
                    published_at = datetime.now(timezone.utc)
            else:
                published_at = datetime.now(timezone.utc)
            if published_at < since:
                continue
            title = item.get("headline") or ""
            if not title:
                continue
            url = item.get("url")
            raw_id = item.get("id")
            article_id = str(raw_id) if raw_id else stable_article_id(url, title)
            if article_id in seen:
                continue
            seen.add(article_id)
            articles.append(
                NewsArticle(
                    id=article_id,
                    ticker=ticker,
                    title=str(title),
                    url=(str(url) if url else None),
                    publisher=(str(item.get("source")) if item.get("source") else None),
                    summary=(str(item.get("summary")) if item.get("summary") else None),
                    published_at=published_at,
                )
            )
        articles.sort(key=lambda a: a.published_at, reverse=True)
        return articles

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
