from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from telegram.constants import ParseMode

from app.analysis.digest import synthesize
from app.formatters.digest_fmt import format_digest
from app.logging_conf import get_logger
from app.providers.market_yahoo import MarketYahooProvider

logger = get_logger(__name__)

CHUNK_DELAY = 0.4
BROADCAST_DELAY = 0.05


def _digest_prices(quotes) -> dict[str, float]:
    return {symbol: quote.price for symbol, quote in quotes.items()}


async def _build_digest(services):
    symbols = MarketYahooProvider.digest_symbols()
    quotes = await services.market.get_quotes(symbols)
    if not quotes:
        return None, {}
    union = await services.whitelist.union_active()
    earnings = await services.market.get_earnings(sorted(union)) if union else []
    prev = await services.snapshots.get_all()
    synthesis = await synthesize(services.llm, quotes, prev, earnings)
    when_local = datetime.now(timezone.utc).astimezone(services.settings.tz)
    chunks = format_digest(quotes, prev, earnings, synthesis, when_local)
    return chunks, _digest_prices(quotes)


async def _send_chunks(bot, chat_id: int, chunks: list[str]) -> bool:
    sent = False
    for chunk in chunks:
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=chunk,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            sent = True
        except Exception:
            logger.warning("digest_send_failed", extra={"chat_id": chat_id})
        await asyncio.sleep(CHUNK_DELAY)
    return sent


def make_digest_job(services):
    async def digest_job(context) -> None:
        chunks, prices = await _build_digest(services)
        if not chunks:
            logger.warning("digest_no_data")
            return
        recipients = await services.users.active_ids()
        for user_id in recipients:
            await _send_chunks(context.bot, user_id, chunks)
            await asyncio.sleep(BROADCAST_DELAY)
        if prices:
            await services.snapshots.upsert_many(prices)
        logger.info(
            "digest_broadcast",
            extra={"recipients": len(recipients), "symbols": len(prices)},
        )

    return digest_job


def make_digest_now(services, bot):
    async def digest_now(user_id: int) -> None:
        chunks, _ = await _build_digest(services)
        if not chunks:
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text="Market data is unavailable right now.",
                )
            except Exception:
                logger.warning("digest_send_failed", extra={"chat_id": user_id})
            return
        await _send_chunks(bot, user_id, chunks)

    return digest_now
