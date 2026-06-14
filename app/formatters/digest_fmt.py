from __future__ import annotations

from datetime import datetime

from app.formatters.telegram import bold, escape_html, italic, split_message
from app.providers.base import EarningsEvent, Quote
from app.providers.market_yahoo import DIGEST_INSTRUMENTS

_CATEGORY_TITLES = {
    "index": "Indices",
    "fx": "FX",
    "crypto": "Crypto",
    "commodity": "Commodities",
    "rate": "Rates",
    "volatility": "Volatility",
    "dollar": "Dollar",
}
_CATEGORY_ORDER = ["index", "fx", "crypto", "commodity", "rate", "volatility", "dollar"]
_OUTLIER_THRESHOLD = 2.0


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}%"


def _since_last(symbol: str, price: float, prev_snapshot: dict[str, float]) -> str | None:
    previous = prev_snapshot.get(symbol)
    if previous is None or previous == 0:
        return None
    return f"{(price - previous) / previous * 100.0:+.2f}%"


def _line(quote: Quote, prev_snapshot: dict[str, float]) -> str:
    pct = quote.change_pct
    marker = " ⚠️" if pct is not None and abs(pct) >= _OUTLIER_THRESHOLD else ""
    level = f"{quote.price:.3f}" if quote.category == "rate" else f"{quote.price:,.2f}"
    since = _since_last(quote.symbol, quote.price, prev_snapshot)
    tail = f" | since last {since}" if since else ""
    return f"{escape_html(quote.name)}: {level} ({_fmt_pct(pct)} d/d{tail}){marker}"


def format_digest(
    quotes: dict[str, Quote],
    prev_snapshot: dict[str, float],
    earnings: list[EarningsEvent],
    synthesis: str,
    when_local: datetime,
) -> list[str]:
    sections: list[str] = [bold(f"📊 Market Digest — {when_local.strftime('%a %d %b %H:%M %Z')}"), ""]

    by_category: dict[str, list[str]] = {}
    missing: list[str] = []
    for instrument in DIGEST_INSTRUMENTS:
        if instrument.symbol is None or instrument.symbol not in quotes:
            missing.append(instrument.name)
            continue
        quote = quotes[instrument.symbol]
        by_category.setdefault(instrument.category, []).append(_line(quote, prev_snapshot))

    for category in _CATEGORY_ORDER:
        rows = by_category.get(category)
        if not rows:
            continue
        sections.append(bold(_CATEGORY_TITLES.get(category, category.title())))
        sections.extend(rows)
        sections.append("")

    if earnings:
        sections.append(bold("Earnings ahead"))
        for event in earnings[:10]:
            sections.append(f"{escape_html(event.ticker)} — {event.date.isoformat()}")
        sections.append("")

    if synthesis:
        sections.append(bold("Analysis"))
        sections.append(escape_html(synthesis))
        sections.append("")

    if missing:
        sections.append(italic(f"Unavailable this cycle: {', '.join(missing)}"))

    sections.append(italic("Analysis and information only — not investment advice."))
    return split_message("\n".join(sections))
