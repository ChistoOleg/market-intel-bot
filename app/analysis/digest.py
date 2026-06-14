from __future__ import annotations

from app.analysis.llm import LLMEngine
from app.logging_conf import get_logger
from app.providers.base import EarningsEvent, Quote
from app.providers.market_yahoo import DIGEST_INSTRUMENTS

logger = get_logger(__name__)

DIGEST_SYSTEM = (
    "You are a senior cross-asset markets analyst writing a concise institutional brief for a "
    "professional investor. Given the latest moves, write a tight synthesis with no filler and no "
    "headline regurgitation. Cover what changed across the major moves, why it matters, plausible "
    "second-order effects, and what to watch next. Prefer cause-and-effect reasoning over restating "
    "numbers the reader already has. Keep it under 220 words. Present information and analysis only, "
    "never personalised investment advice."
)


def _pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}%"


def _delta_since_last(quote: Quote, prev_snapshot: dict[str, float]) -> str:
    previous = prev_snapshot.get(quote.symbol)
    if previous is None or previous == 0:
        return "n/a"
    return f"{(quote.price - previous) / previous * 100.0:+.2f}%"


def build_movers(quotes: dict[str, Quote], limit: int = 4) -> tuple[list[Quote], list[Quote]]:
    ranked = [q for q in quotes.values() if q.change_pct is not None]
    ranked.sort(key=lambda q: q.change_pct or 0.0, reverse=True)
    gainers = ranked[:limit]
    losers = list(reversed(ranked[-limit:])) if ranked else []
    return gainers, losers


def render_data_block(
    quotes: dict[str, Quote],
    prev_snapshot: dict[str, float],
    earnings: list[EarningsEvent],
) -> str:
    lines: list[str] = []
    for instrument in DIGEST_INSTRUMENTS:
        if instrument.symbol is None:
            continue
        quote = quotes.get(instrument.symbol)
        if quote is None:
            continue
        lines.append(
            f"{instrument.name}: level {quote.price:,.2f}, "
            f"d/d {_pct(quote.change_pct)}, "
            f"since last digest {_delta_since_last(quote, prev_snapshot)}"
        )
    if earnings:
        upcoming = ", ".join(f"{e.ticker} {e.date.isoformat()}" for e in earnings[:10])
        lines.append(f"Upcoming earnings: {upcoming}")
    return "\n".join(lines)


async def synthesize(
    engine: LLMEngine,
    quotes: dict[str, Quote],
    prev_snapshot: dict[str, float],
    earnings: list[EarningsEvent],
) -> str:
    data_block = render_data_block(quotes, prev_snapshot, earnings)
    if not data_block:
        return ""
    try:
        return await engine.complete(
            model=engine.digest_model,
            system=DIGEST_SYSTEM,
            user=f"Latest market data:\n{data_block}",
            max_tokens=engine.digest_max_tokens,
        )
    except Exception:
        logger.warning("digest_synthesis_failed")
        return ""
