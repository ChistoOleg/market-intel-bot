from __future__ import annotations

import asyncio
import math
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

import yfinance as yf

from app.logging_conf import get_logger
from app.providers.base import EarningsEvent, MarketDataProvider, Quote
from app.providers.http import TTLCache, run_blocking, with_retries

logger = get_logger(__name__)


class Instrument(NamedTuple):
    symbol: str | None
    name: str
    category: str


DIGEST_INSTRUMENTS: list[Instrument] = [
    Instrument("^GSPC", "S&P 500", "index"),
    Instrument("^IXIC", "Nasdaq Composite", "index"),
    Instrument("^DJI", "Dow Jones", "index"),
    Instrument("^FTSE", "FTSE 100", "index"),
    Instrument("^GDAXI", "DAX", "index"),
    Instrument("^N225", "Nikkei 225", "index"),
    Instrument("EURUSD=X", "EUR/USD", "fx"),
    Instrument("GBPUSD=X", "GBP/USD", "fx"),
    Instrument("USDJPY=X", "USD/JPY", "fx"),
    Instrument("EURGBP=X", "EUR/GBP", "fx"),
    Instrument("BTC-USD", "Bitcoin", "crypto"),
    Instrument("ETH-USD", "Ethereum", "crypto"),
    Instrument("CL=F", "WTI Crude", "commodity"),
    Instrument("GC=F", "Gold", "commodity"),
    Instrument("^TNX", "US 10Y Yield", "rate"),
    Instrument(None, "UK 10Y Gilt Yield", "rate"),
    Instrument("^VIX", "VIX", "volatility"),
    Instrument("DX-Y.NYB", "US Dollar Index", "dollar"),
]


def _clean_number(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


class MarketYahooProvider(MarketDataProvider):
    name = "yahoo"

    def __init__(self, *, retries: int = 3, cache_ttl: float = 60.0) -> None:
        self._retries = retries
        self._cache: TTLCache = TTLCache(cache_ttl)
        self._meta = {
            inst.symbol: (inst.name, inst.category)
            for inst in DIGEST_INSTRUMENTS
            if inst.symbol is not None
        }

    @staticmethod
    def digest_symbols() -> list[str]:
        return [inst.symbol for inst in DIGEST_INSTRUMENTS if inst.symbol is not None]

    async def get_digest_quotes(self) -> dict[str, Quote]:
        return await self.get_quotes(self.digest_symbols())

    async def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        async def fetch(symbol: str) -> tuple[str, Quote | None]:
            cached = self._cache.get(symbol)
            if cached is not None:
                return symbol, cached
            try:
                quote = await with_retries(
                    lambda: run_blocking(self._fetch_one, symbol),
                    retries=self._retries,
                )
            except Exception:
                logger.warning("quote_fetch_failed", extra={"symbol": symbol})
                return symbol, None
            if quote is not None:
                self._cache.set(symbol, quote)
            return symbol, quote

        results: dict[str, Quote] = {}
        for symbol, quote in await asyncio.gather(*(fetch(s) for s in symbols)):
            if quote is not None:
                results[symbol] = quote
        return results

    def _fetch_one(self, symbol: str) -> Quote | None:
        name, category = self._meta.get(symbol, (symbol, "other"))
        ticker = yf.Ticker(symbol)
        price: float | None = None
        prev: float | None = None
        currency = None
        fast = getattr(ticker, "fast_info", None)
        if fast is not None:
            price = _clean_number(self._fast_get(fast, "last_price", "lastPrice"))
            prev = _clean_number(self._fast_get(fast, "previous_close", "previousClose"))
            currency = self._fast_get(fast, "currency", "currency")
        if price is None or prev is None:
            history = ticker.history(period="5d", interval="1d")
            if history is not None and not history.empty and "Close" in history:
                closes = history["Close"].dropna()
                if price is None and len(closes) >= 1:
                    price = _clean_number(closes.iloc[-1])
                if prev is None and len(closes) >= 2:
                    prev = _clean_number(closes.iloc[-2])
        if price is None:
            return None
        return Quote(
            symbol=symbol,
            name=name,
            category=category,
            price=price,
            prev_close=prev,
            currency=(str(currency) if currency else None),
            as_of=datetime.now(timezone.utc),
        )

    @staticmethod
    def _fast_get(fast, attr: str, key: str):
        try:
            value = getattr(fast, attr)
            if value is not None:
                return value
        except Exception:
            pass
        try:
            return fast[key]
        except Exception:
            return None

    async def get_earnings(self, symbols: list[str], within_days: int = 14) -> list[EarningsEvent]:
        today = date.today()
        horizon = today + timedelta(days=within_days)

        async def fetch(symbol: str) -> list[EarningsEvent]:
            try:
                dates = await with_retries(
                    lambda: run_blocking(self._fetch_earnings_dates, symbol),
                    retries=self._retries,
                )
            except Exception:
                logger.warning("earnings_fetch_failed", extra={"symbol": symbol})
                return []
            return [
                EarningsEvent(ticker=symbol, date=d)
                for d in dates
                if today <= d <= horizon
            ]

        events: list[EarningsEvent] = []
        for chunk in await asyncio.gather(*(fetch(s) for s in symbols)):
            events.extend(chunk)
        events.sort(key=lambda e: e.date)
        return events

    def _fetch_earnings_dates(self, symbol: str) -> list[date]:
        ticker = yf.Ticker(symbol)
        calendar = ticker.calendar
        raw_dates: list = []
        if isinstance(calendar, dict):
            value = calendar.get("Earnings Date")
            if value is None:
                value = calendar.get("earningsDate")
            if isinstance(value, (list, tuple)):
                raw_dates = list(value)
            elif value is not None:
                raw_dates = [value]
        else:
            try:
                index = getattr(calendar, "index", [])
                if calendar is not None and "Earnings Date" in index:
                    cell = calendar.loc["Earnings Date"]
                    values = getattr(cell, "values", None)
                    raw_dates = list(values) if values is not None else [cell]
            except Exception:
                raw_dates = []
        out: list[date] = []
        for item in raw_dates:
            converted = self._to_date(item)
            if converted is not None:
                out.append(converted)
        return out

    @staticmethod
    def _to_date(value) -> date | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        to_pydatetime = getattr(value, "to_pydatetime", None)
        if callable(to_pydatetime):
            try:
                return to_pydatetime().date()
            except Exception:
                return None
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value).date()
            except ValueError:
                return None
        return None
