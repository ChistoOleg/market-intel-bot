from __future__ import annotations

from datetime import timedelta

from app.providers.market_yahoo import MarketYahooProvider
from app.providers.news_finnhub import FinnhubNewsProvider
from app.providers.news_yahoo import NewsYahooProvider
from tests.fakes import NOW


def test_digest_symbols():
    symbols = MarketYahooProvider.digest_symbols()
    assert "DX-Y.NYB" in symbols
    assert "^VIX" in symbols
    assert len(symbols) == 17


async def test_market_returns_dict_without_raising():
    provider = MarketYahooProvider(retries=0)
    result = await provider.get_quotes(["AAPL"])
    assert isinstance(result, dict)


async def test_news_returns_list_without_raising():
    provider = NewsYahooProvider(retries=0)
    result = await provider.get_news("AAPL", NOW - timedelta(hours=24))
    assert isinstance(result, list)


async def test_finnhub_disabled_without_key():
    provider = FinnhubNewsProvider("")
    assert provider.available is False
    assert await provider.get_news("AAPL", NOW - timedelta(hours=24)) == []
