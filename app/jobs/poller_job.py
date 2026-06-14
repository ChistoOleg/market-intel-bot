from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from telegram.constants import ParseMode

from app.analysis.classify import classify
from app.formatters.alert_fmt import format_news_alert, format_price_alert
from app.jobs.schedule import is_crypto_symbol, is_market_window
from app.logging_conf import get_logger

logger = get_logger(__name__)

SEND_DELAY = 0.05
MAX_ARTICLES_PER_TICKER = 5
ALERT_COOLDOWN_SECONDS = 6 * 3600


async def _safe_send(bot, chat_id: int, text: str) -> bool:
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return True
    except Exception:
        logger.warning("alert_send_failed", extra={"chat_id": chat_id})
        return False


async def _fetch_news(services, ticker: str, since: datetime):
    for provider in services.news_providers:
        if not getattr(provider, "available", True):
            continue
        items = await provider.get_news(ticker, since)
        if items:
            return items
    return []


async def _run_news(services, bot, tickers: list[str], since: datetime) -> None:
    analyses: dict[str, object] = {}
    for ticker in tickers:
        try:
            articles = await _fetch_news(services, ticker, since)
        except Exception:
            logger.warning("news_fetch_failed", extra={"ticker": ticker})
            continue
        if not articles:
            continue
        holders = await services.whitelist.holders_of(ticker)
        if not holders:
            continue
        for article in articles[:MAX_ARTICLES_PER_TICKER]:
            recipients = []
            for user_id in holders:
                if not await services.sent_alerts.was_sent(user_id, ticker, article.id):
                    recipients.append(user_id)
            if not recipients:
                continue
            if article.id not in analyses:
                analyses[article.id] = await classify(services.llm, article)
            text = format_news_alert(article, analyses[article.id])
            for user_id in recipients:
                if await _safe_send(bot, user_id, text):
                    await services.sent_alerts.mark_sent(user_id, ticker, article.id)
                await asyncio.sleep(SEND_DELAY)


def _in_cooldown(alert, now_utc: datetime) -> bool:
    if not alert.cooldown_until:
        return False
    try:
        until = datetime.fromisoformat(alert.cooldown_until)
    except ValueError:
        return False
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return now_utc < until


def _alert_triggered(alert, quote) -> bool:
    if alert.kind == "price":
        if alert.operator == ">":
            return quote.price > alert.value
        if alert.operator == "<":
            return quote.price < alert.value
        return False
    if alert.kind == "pct":
        pct = quote.change_pct
        if pct is None:
            return False
        if alert.operator == "+":
            return pct >= alert.value
        if alert.operator == "-":
            return pct <= -alert.value
    return False


async def _run_alerts(services, bot, tickers: list[str], now_utc: datetime) -> None:
    quotes = await services.market.get_quotes(tickers)
    if not quotes:
        return
    ticker_set = set(tickers)
    for alert in await services.alerts.active():
        if alert.ticker not in ticker_set or alert.ticker not in quotes:
            continue
        if _in_cooldown(alert, now_utc):
            continue
        quote = quotes[alert.ticker]
        if not _alert_triggered(alert, quote):
            continue
        text = format_price_alert(alert, quote)
        await _safe_send(bot, alert.user_id, text)
        if alert.repeat:
            until = (now_utc + timedelta(seconds=ALERT_COOLDOWN_SECONDS)).isoformat()
            await services.alerts.set_cooldown(alert.id, until)
        else:
            await services.alerts.deactivate(alert.id)
        await asyncio.sleep(SEND_DELAY)


def make_poller_job(services):
    async def poller_job(context) -> None:
        settings = services.settings
        bot = context.bot
        now_utc = datetime.now(timezone.utc)
        now_local = now_utc.astimezone(settings.tz)
        tick = context.bot_data.get("poll_tick", 0) + 1
        context.bot_data["poll_tick"] = tick

        in_window = is_market_window(
            now_local, settings.market_open_hour, settings.market_close_hour
        )
        market_interval = max(1, settings.poll_interval_market_seconds)
        offhours_multiple = max(
            1, round(settings.poll_interval_offhours_seconds / market_interval)
        )
        offhours_boundary = (tick % offhours_multiple == 0)

        def should(symbol: str) -> bool:
            return is_crypto_symbol(symbol) or in_window or offhours_boundary

        since = now_utc - timedelta(hours=settings.news_lookback_hours)
        news_tickers = sorted(t for t in await services.whitelist.union_active() if should(t))
        if news_tickers:
            await _run_news(services, bot, news_tickers, since)

        alert_tickers = sorted(t for t in await services.alerts.active_tickers() if should(t))
        if alert_tickers:
            await _run_alerts(services, bot, alert_tickers, now_utc)

    return poller_job
