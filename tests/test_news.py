"""News enrichment tests. No network."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from qros.agent.models import SymbolContext
from qros.agent.prompts import format_context
from qros.news import (
    NewsFeed,
    NewsItem,
    NullNewsProvider,
    OpenAIWebSearchNews,
    YahooFinanceNewsProvider,
)


@dataclass
class FakeResponse:
    output_parsed: Any = None


@dataclass
class FakeResponses:
    parsed: NewsFeed | None = None
    should_raise: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)

    def parse(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        if self.should_raise:
            raise RuntimeError("network unavailable")
        return FakeResponse(self.parsed)


class FakeUrlResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self) -> FakeUrlResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


class FakeTicker:
    def __init__(self, news: list[dict[str, object]]) -> None:
        self.news = news


def test_null_news_provider_returns_empty_list() -> None:
    assert NullNewsProvider().get_news("AAPL") == []


def test_yahoo_finance_news_provider_parses_rss_links() -> None:
    payload = b"""<?xml version="1.0"?>
    <rss><channel>
      <item>
        <title>Astera Labs announces new product</title>
        <link>https://finance.yahoo.com/news/alab-product</link>
        <source>Yahoo Finance</source>
        <pubDate>Thu, 18 Jun 2026 12:00:00 GMT</pubDate>
        <description>Market-relevant summary.</description>
      </item>
    </channel></rss>"""
    calls: list[str] = []

    def opener(url: str, **_kwargs: object) -> FakeUrlResponse:
        calls.append(url)
        return FakeUrlResponse(payload)

    provider = YahooFinanceNewsProvider(max_items=3, opener=opener)

    items = provider.get_news("ALAB")

    assert "s=ALAB" in calls[0]
    assert len(items) == 1
    assert items[0].title == "Astera Labs announces new product"
    assert items[0].url == "https://finance.yahoo.com/news/alab-product"
    assert items[0].source == "Yahoo Finance"
    assert items[0].published_at is not None


def test_yahoo_finance_news_provider_handles_network_errors() -> None:
    def opener(_url: str, **_kwargs: object) -> FakeUrlResponse:
        raise OSError("offline")

    provider = YahooFinanceNewsProvider(opener=opener, ticker_factory=lambda _symbol: FakeTicker([]))

    assert provider.get_news("ALAB") == []


def test_yahoo_finance_news_provider_falls_back_to_yfinance_news() -> None:
    def opener(_url: str, **_kwargs: object) -> FakeUrlResponse:
        raise OSError("rss unavailable")

    provider = YahooFinanceNewsProvider(
        max_items=1,
        opener=opener,
        ticker_factory=lambda _symbol: FakeTicker(
            [
                {
                    "content": {
                        "title": "Astera Labs latest headline",
                        "summary": "Fresh market summary.",
                        "displayTime": "2026-06-18T21:06:40Z",
                        "provider": {"displayName": "Yahoo Finance"},
                        "clickThroughUrl": {"url": "https://finance.yahoo.com/news/alab"},
                    }
                }
            ]
        ),
    )

    items = provider.get_news("ALAB")

    assert len(items) == 1
    assert items[0].title == "Astera Labs latest headline"
    assert items[0].url == "https://finance.yahoo.com/news/alab"
    assert items[0].published_at is not None


def test_openai_web_search_news_uses_structured_output_and_tool() -> None:
    responses = FakeResponses(
        parsed=NewsFeed(
            items=[
                NewsItem(title="Apple announces product update", url="https://example.com/a"),
                NewsItem(title="Second headline"),
            ]
        )
    )
    provider = OpenAIWebSearchNews(responses, max_items=1)

    items = provider.get_news("AAPL", company="Apple")

    assert len(items) == 1
    assert items[0].title == "Apple announces product update"
    call = responses.calls[0]
    assert call["tools"] == [{"type": "web_search"}]
    assert call["text_format"] is NewsFeed
    assert "Apple (AAPL)" in call["input"][1]["content"]


def test_openai_web_search_news_handles_sdk_errors() -> None:
    provider = OpenAIWebSearchNews(FakeResponses(should_raise=True))

    assert provider.get_news("AAPL") == []


def test_format_context_renders_recent_headlines() -> None:
    ctx = SymbolContext(
        symbol="AAPL",
        current_price=100,
        forecast_price=110,
        forecast_std=3,
        forecast_confidence=0.7,
        news=[NewsItem(title="Apple beats estimates", source="Newswire", url="https://n.test/a")],
    )

    rendered = format_context(ctx)

    assert "Recent headlines:" in rendered
    assert "- Apple beats estimates (Newswire) - https://n.test/a" in rendered
