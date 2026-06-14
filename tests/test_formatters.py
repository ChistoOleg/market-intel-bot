from __future__ import annotations

from datetime import date, timedelta

from app.analysis.classify import ArticleAnalysis
from app.formatters.alert_fmt import format_news_alert, format_price_alert
from app.formatters.digest_fmt import format_digest
from app.formatters.telegram import escape_html, split_message
from app.providers.base import EarningsEvent, NewsArticle
from app.storage.repositories import Alert
from tests.fakes import NOW, quote


def test_escape_and_split():
    assert escape_html("a<b&c>d") == "a&lt;b&amp;c&gt;d"
    big = "\n".join("x" * 100 for _ in range(100))
    chunks = split_message(big, limit=500)
    assert all(len(c) <= 500 for c in chunks)
    assert "".join(chunks).replace("\n", "") == big.replace("\n", "")


def test_format_digest():
    quotes = {
        "^GSPC": quote("^GSPC", "S&P 500", "index", 5000.0, 4900.0),
        "^TNX": quote("^TNX", "US 10Y Yield", "rate", 4.45, 4.40),
    }
    earnings = [EarningsEvent("AAPL", date.today() + timedelta(days=2))]
    chunks = format_digest(quotes, {"^GSPC": 4950.0}, earnings, "Synthesis here.", NOW.astimezone())
    text = "\n".join(chunks)
    assert "Market Digest" in text
    assert "S&amp;P 500" in text
    assert "⚠️" in text
    assert "since last" in text
    assert "Earnings ahead" in text
    assert "UK 10Y Gilt Yield" in text
    assert "not investment advice" in text


def test_news_alert_with_analysis():
    article = NewsArticle("n1", "TST", "Title", "http://x?a=1&b=2", "Reuters", "summary", NOW)
    analysis = ArticleAnalysis("S", "bullish", "up", "high", True, "why", "watch")
    text = format_news_alert(article, analysis)
    assert "🔔 TST" in text
    assert "bullish" in text
    assert "Why it matters" in text
    assert "http://x?a=1&amp;b=2" in text


def test_news_alert_without_analysis():
    article = NewsArticle("n1", "TST", "Title", None, None, None, NOW)
    text = format_news_alert(article, None)
    assert "🔔 TST" in text
    assert "not investment advice" in text


def test_price_alert():
    alert = Alert(1, 1, "AAPL", "price", ">", 200.0, False, None, True, "")
    text = format_price_alert(alert, quote("AAPL", "AAPL", "other", 201.0, 195.0))
    assert "Price alert" in text
    assert "above 200" in text
