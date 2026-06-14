from __future__ import annotations

from app.analysis.classify import ArticleAnalysis, classify
from app.analysis.digest import build_movers, render_data_block, synthesize
from app.analysis.llm import LLMEngine
from app.providers.base import NewsArticle
from tests.fakes import NOW, FakeEngine, quote


def test_parse_json_plain():
    assert LLMEngine.parse_json('{"a": 1}') == {"a": 1}


def test_parse_json_fenced():
    assert LLMEngine.parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_json_with_prose():
    assert LLMEngine.parse_json('Sure, here: {"a": 1} — done') == {"a": 1}


def test_parse_json_invalid():
    assert LLMEngine.parse_json("no json here") is None
    assert LLMEngine.parse_json("") is None


async def test_classify_ok():
    article = NewsArticle("n1", "TST", "title", None, "Reuters", None, NOW)
    result = await classify(FakeEngine(), article)
    assert isinstance(result, ArticleAnalysis)
    assert result.sentiment == "bullish"
    assert result.material is True


async def test_classify_bad_json_returns_none():
    article = NewsArticle("n1", "TST", "title", None, None, None, NOW)
    result = await classify(FakeEngine(classify_payload="not json at all"), article)
    assert result is None


async def test_classify_coerces_invalid_enums():
    payload = '{"sentiment":"weird","impact_direction":"sideways","impact_magnitude":"x"}'
    article = NewsArticle("n1", "TST", "title", None, None, None, NOW)
    result = await classify(FakeEngine(classify_payload=payload), article)
    assert result.sentiment == "neutral"
    assert result.impact_direction == "unclear"
    assert result.impact_magnitude == "low"


def test_build_movers_ranks_by_change():
    quotes = {
        "A": quote("A", "A", "index", 110, 100),
        "B": quote("B", "B", "index", 90, 100),
    }
    gainers, losers = build_movers(quotes)
    assert gainers[0].symbol == "A"
    assert losers[0].symbol == "B"


def test_render_data_block_uses_digest_universe():
    quotes = {"^GSPC": quote("^GSPC", "S&P 500", "index", 5000, 4900)}
    block = render_data_block(quotes, {"^GSPC": 4950}, [])
    assert "S&P 500" in block
    assert "since last digest" in block


async def test_synthesize():
    quotes = {"^GSPC": quote("^GSPC", "S&P 500", "index", 5000, 4900)}
    text = await synthesize(FakeEngine(), quotes, {}, [])
    assert "Synthesis text." in text


async def test_synthesize_empty_when_no_data():
    text = await synthesize(FakeEngine(), {}, {}, [])
    assert text == ""
