from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.jobs.digest_job import _build_digest, make_digest_job
from app.jobs.poller_job import _alert_triggered, _in_cooldown, _run_alerts, _run_news
from app.jobs.schedule import is_crypto_symbol, is_market_window
from app.providers.base import EarningsEvent, NewsArticle
from tests.fakes import NOW, FakeBot, FakeContext, FakeMarket, FakeNews, make_services, quote

LDN = ZoneInfo("Europe/London")


def test_market_window():
    assert is_market_window(datetime(2026, 6, 4, 10, tzinfo=LDN), 8, 21) is True
    assert is_market_window(datetime(2026, 6, 4, 23, tzinfo=LDN), 8, 21) is False
    assert is_market_window(datetime(2026, 6, 6, 12, tzinfo=LDN), 8, 21) is False


def test_crypto_symbol():
    assert is_crypto_symbol("BTC-USD") is True
    assert is_crypto_symbol("eth-usd") is True
    assert is_crypto_symbol("EURUSD=X") is False
    assert is_crypto_symbol("AAPL") is False


class _Quote:
    def __init__(self, price, pct):
        self.price = price
        self._pct = pct

    @property
    def change_pct(self):
        return self._pct


class _Alert:
    def __init__(self, kind, operator, value):
        self.kind = kind
        self.operator = operator
        self.value = value


def test_alert_triggered():
    assert _alert_triggered(_Alert("price", ">", 200), _Quote(201, 0)) is True
    assert _alert_triggered(_Alert("price", ">", 200), _Quote(199, 0)) is False
    assert _alert_triggered(_Alert("price", "<", 180), _Quote(179, 0)) is True
    assert _alert_triggered(_Alert("pct", "+", 5), _Quote(0, 5.1)) is True
    assert _alert_triggered(_Alert("pct", "-", 7), _Quote(0, -7.2)) is True
    assert _alert_triggered(_Alert("pct", "+", 5), _Quote(0, None)) is False


def test_in_cooldown():
    class NoCooldown:
        cooldown_until = None

    class FutureCooldown:
        cooldown_until = (NOW + timedelta(hours=1)).isoformat()

    assert _in_cooldown(NoCooldown(), NOW) is False
    assert _in_cooldown(FutureCooldown(), NOW) is True


async def test_digest_broadcast_and_since_last(db):
    quotes = {
        "^GSPC": quote("^GSPC", "S&P 500", "index", 5000, 4900),
        "^VIX": quote("^VIX", "VIX", "volatility", 15, 16),
    }
    earnings = [EarningsEvent("AAPL", date.today() + timedelta(days=2))]
    services = make_services(db, market=FakeMarket(quotes, earnings))
    await services.users.register(1)
    await services.users.register(2)
    await services.whitelist.add(1, "AAPL")

    bot = FakeBot()
    await make_digest_job(services)(FakeContext(bot))
    assert {chat_id for chat_id, _ in bot.sent} == {1, 2}
    assert await services.snapshots.get("^GSPC") == 5000.0

    quotes["^GSPC"] = quote("^GSPC", "S&P 500", "index", 5100, 5000)
    chunks, _ = await _build_digest(services)
    assert any("since last" in chunk for chunk in chunks)


async def test_news_fanout_and_dedup(db):
    articles = [
        NewsArticle("n1", "TST", "A", "u1", "Reuters", None, NOW),
        NewsArticle("n2", "TST", "B", "u2", "FT", None, NOW),
    ]
    services = make_services(db, news=FakeNews({"TST": articles}))
    await services.users.register(1)
    await services.users.register(2)
    await services.whitelist.add(1, "TST")
    await services.whitelist.add(2, "TST")

    bot = FakeBot()
    await _run_news(services, bot, ["TST"], NOW - timedelta(hours=24))
    assert len(bot.sent) == 4

    bot_again = FakeBot()
    await _run_news(services, bot_again, ["TST"], NOW - timedelta(hours=24))
    assert len(bot_again.sent) == 0


async def test_price_alert_lifecycle(db):
    quotes = {"AAPL": quote("AAPL", "AAPL", "other", 201, 195)}
    services = make_services(db, market=FakeMarket(quotes))
    await services.users.register(1)

    one_shot = await services.alerts.add(1, "AAPL", "price", ">", 200.0, repeat=False)
    bot = FakeBot()
    await _run_alerts(services, bot, ["AAPL"], NOW)
    assert len(bot.sent) == 1
    assert all(a.id != one_shot for a in await services.alerts.active())

    repeating = await services.alerts.add(1, "AAPL", "price", ">", 200.0, repeat=True)
    bot = FakeBot()
    await _run_alerts(services, bot, ["AAPL"], NOW)
    assert len(bot.sent) == 1
    active = {a.id: a for a in await services.alerts.active()}
    assert repeating in active and active[repeating].cooldown_until is not None

    bot = FakeBot()
    await _run_alerts(services, bot, ["AAPL"], NOW)
    assert len(bot.sent) == 0
