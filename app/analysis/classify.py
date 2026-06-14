from __future__ import annotations

from dataclasses import dataclass

from app.analysis.llm import LLMEngine
from app.logging_conf import get_logger
from app.providers.base import NewsArticle

logger = get_logger(__name__)

CLASSIFY_SYSTEM = (
    "You are a markets analyst classifying a single news item for a professional investor. "
    "Be terse, concrete, and neutral. Output information and analysis only, never personalised "
    "investment advice. Respond with a single JSON object and nothing else, using exactly these keys: "
    "summary (one sentence), sentiment (one of: bullish, bearish, neutral), "
    "impact_direction (one of: up, down, mixed, unclear), "
    "impact_magnitude (one of: low, medium, high), material (true or false), "
    "why_it_matters (one sentence), what_to_watch (one sentence)."
)

_SENTIMENTS = {"bullish", "bearish", "neutral"}
_DIRECTIONS = {"up", "down", "mixed", "unclear"}
_MAGNITUDES = {"low", "medium", "high"}


@dataclass
class ArticleAnalysis:
    summary: str
    sentiment: str
    impact_direction: str
    impact_magnitude: str
    material: bool
    why_it_matters: str
    what_to_watch: str


def _coerce(value, allowed: set[str], default: str) -> str:
    if isinstance(value, str) and value.strip().lower() in allowed:
        return value.strip().lower()
    return default


async def classify(engine: LLMEngine, article: NewsArticle) -> ArticleAnalysis | None:
    user = (
        f"Ticker: {article.ticker}\n"
        f"Headline: {article.title}\n"
        f"Publisher: {article.publisher or 'unknown'}\n"
        f"Published: {article.published_at.isoformat()}\n"
        f"Body: {article.summary or '(no body text available)'}"
    )
    try:
        raw = await engine.complete(
            model=engine.classify_model,
            system=CLASSIFY_SYSTEM,
            user=user,
            max_tokens=engine.classify_max_tokens,
        )
    except Exception:
        logger.warning(
            "classify_failed",
            extra={"ticker": article.ticker, "article_id": article.id},
        )
        return None
    data = engine.parse_json(raw)
    if not isinstance(data, dict):
        return None
    return ArticleAnalysis(
        summary=str(data.get("summary") or "").strip(),
        sentiment=_coerce(data.get("sentiment"), _SENTIMENTS, "neutral"),
        impact_direction=_coerce(data.get("impact_direction"), _DIRECTIONS, "unclear"),
        impact_magnitude=_coerce(data.get("impact_magnitude"), _MAGNITUDES, "low"),
        material=bool(data.get("material")),
        why_it_matters=str(data.get("why_it_matters") or "").strip(),
        what_to_watch=str(data.get("what_to_watch") or "").strip(),
    )
