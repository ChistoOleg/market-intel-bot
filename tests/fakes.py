from __future__ import annotations

from datetime import datetime, timezone

from app.analysis.llm import LLMEngine
from app.bot import Services
from app.config import Settings
from app.providers.base import MarketDataProvider, NewsProvider, Quote
from app.storage.repositories import (
    AlertsRepo,
    SentAlertsRepo,
    SnapshotRepo,
    UsersRepo,
    WhitelistRepo,
)

NOW = datetime.now(timezone.utc)


def quote(symbol, name, category, price, prev, currency="USD"):
    return Quote(symbol, name, category, price, prev, currency, NOW)


class FakeMarket(MarketDataProvider):
    name = "fake"

    def __init__(self, quotes=None, earnings=None):
        self.quotes = quotes or {}
        self.earnings = earnings or []

    async def get_quotes(self, symbols):
        return {s: self.quotes[s] for s in symbols if s in self.quotes}

    async def get_earnings(self, symbols, within_days=14):
        wanted = set(symbols)
        return [e for e in self.earnings if e.ticker in wanted]


class FakeNews(NewsProvider):
    name = "fake"

    def __init__(self, by_ticker=None, available=True):
        self.by_ticker = by_ticker or {}
        self._available = available

    @property
    def available(self):
        return self._available

    async def get_news(self, ticker, since):
        return list(self.by_ticker.get(ticker, []))


class FakeEngine:
    digest_model = "digest"
    classify_model = "classify"
    digest_max_tokens = 50
    classify_max_tokens = 50

    def __init__(self, classify_payload=None, digest_text="Synthesis text."):
        self.classify_payload = (
            classify_payload
            if classify_payload is not None
            else (
                '{"summary":"Beat","sentiment":"bullish","impact_direction":"up",'
                '"impact_magnitude":"high","material":true,"why_it_matters":"Margins",'
                '"what_to_watch":"Guidance"}'
            )
        )
        self.digest_text = digest_text

    async def complete(self, *, model, system, user, max_tokens):
        return self.classify_payload if model == self.classify_model else self.digest_text

    @staticmethod
    def parse_json(text):
        return LLMEngine.parse_json(text)


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, parse_mode=None, disable_web_page_preview=None):
        self.sent.append((chat_id, text))


class FakeContext:
    def __init__(self, bot):
        self.bot = bot
        self.bot_data = {}


def make_settings(**overrides):
    base = dict(telegram_bot_token="x:y", owner_telegram_id=1, anthropic_api_key="k")
    base.update(overrides)
    return Settings(**base)


def make_services(db, *, market=None, news=None, engine=None, settings=None):
    return Services(
        settings=settings or make_settings(),
        users=UsersRepo(db),
        whitelist=WhitelistRepo(db),
        alerts=AlertsRepo(db),
        sent_alerts=SentAlertsRepo(db),
        snapshots=SnapshotRepo(db),
        market=market or FakeMarket(),
        news_providers=[news or FakeNews()],
        llm=engine or FakeEngine(),
    )
