from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime


def stable_article_id(url: str | None, title: str | None) -> str:
    basis = (url or "") + "||" + (title or "")
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]


@dataclass
class Quote:
    symbol: str
    name: str
    category: str
    price: float
    prev_close: float | None
    currency: str | None
    as_of: datetime

    @property
    def change(self) -> float | None:
        if self.prev_close is None:
            return None
        return self.price - self.prev_close

    @property
    def change_pct(self) -> float | None:
        if self.prev_close is None or self.prev_close == 0:
            return None
        return (self.price - self.prev_close) / self.prev_close * 100.0


@dataclass
class NewsArticle:
    id: str
    ticker: str
    title: str
    url: str | None
    publisher: str | None
    summary: str | None
    published_at: datetime


@dataclass
class EarningsEvent:
    ticker: str
    date: date


class MarketDataProvider(ABC):
    name: str = "market"

    @abstractmethod
    async def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        ...

    @abstractmethod
    async def get_earnings(self, symbols: list[str], within_days: int = 14) -> list[EarningsEvent]:
        ...


class NewsProvider(ABC):
    name: str = "news"

    @property
    def available(self) -> bool:
        return True

    @abstractmethod
    async def get_news(self, ticker: str, since: datetime) -> list[NewsArticle]:
        ...
