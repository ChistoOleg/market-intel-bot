from __future__ import annotations

from app.analysis.classify import ArticleAnalysis
from app.formatters.telegram import bold, escape_html, italic, link
from app.providers.base import NewsArticle, Quote
from app.storage.repositories import Alert

_SENTIMENT_EMOJI = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}
_DISCLAIMER = "Analysis and information only — not investment advice."


def format_news_alert(article: NewsArticle, analysis: ArticleAnalysis | None) -> str:
    lines: list[str] = [bold(f"🔔 {article.ticker}")]
    if article.url:
        lines.append(link(article.title, article.url))
    else:
        lines.append(escape_html(article.title))

    source_bits: list[str] = []
    if article.publisher:
        source_bits.append(article.publisher)
    source_bits.append(article.published_at.strftime("%d %b %H:%M UTC"))
    lines.append(italic(" • ".join(source_bits)))
    lines.append("")

    if analysis is not None:
        emoji = _SENTIMENT_EMOJI.get(analysis.sentiment, "⚪")
        if analysis.summary:
            lines.append(escape_html(analysis.summary))
            lines.append("")
        material = f" | {bold('Material')}" if analysis.material else ""
        lines.append(
            f"{emoji} {bold('Sentiment')}: {escape_html(analysis.sentiment)} | "
            f"{bold('Impact')}: {escape_html(analysis.impact_direction)} "
            f"({escape_html(analysis.impact_magnitude)}){material}"
        )
        if analysis.why_it_matters:
            lines.append(f"{bold('Why it matters')}: {escape_html(analysis.why_it_matters)}")
        if analysis.what_to_watch:
            lines.append(f"{bold('What to watch')}: {escape_html(analysis.what_to_watch)}")

    lines.append("")
    lines.append(italic(_DISCLAIMER))
    return "\n".join(lines)


def format_price_alert(alert: Alert, quote: Quote) -> str:
    if alert.kind == "pct":
        direction = "up" if alert.operator == "+" else "down"
        condition = f"{direction} {alert.value:g}% or more on the day"
    else:
        relation = "above" if alert.operator == ">" else "below"
        condition = f"{relation} {alert.value:g}"

    pct = quote.change_pct
    pct_text = f"{pct:+.2f}% d/d" if pct is not None else "d/d n/a"
    lines = [
        bold(f"📈 Price alert — {quote.name}"),
        f"{escape_html(quote.symbol)} is {escape_html(condition)}.",
        f"Now {quote.price:,.4f} ({pct_text}).",
        "",
        italic(_DISCLAIMER),
    ]
    return "\n".join(lines)
