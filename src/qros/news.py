"""Optional news providers for research-context enrichment."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any, Protocol
from urllib.parse import quote_plus
from urllib.request import urlopen
from xml.etree import ElementTree

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class NewsItem(BaseModel):
    """One sourced headline or article reference."""

    title: str
    url: str | None = None
    source: str | None = None
    published_at: datetime | None = None
    summary: str | None = None


class NewsFeed(BaseModel):
    """Structured output shape requested from the news-capable model."""

    items: list[NewsItem] = Field(default_factory=list)


class NewsProvider(Protocol):
    """Supplies recent news for a symbol."""

    def get_news(self, symbol: str, company: str | None = None) -> list[NewsItem]: ...


class NullNewsProvider:
    """Offline-safe provider used by default."""

    def get_news(self, symbol: str, company: str | None = None) -> list[NewsItem]:
        return []


class YahooFinanceNewsProvider:
    """Free latest-news provider backed by Yahoo Finance RSS.

    This provider needs no API key. It is intentionally defensive: malformed
    RSS items or transient network failures return an empty list instead of
    breaking the dashboard or research agent.
    """

    def __init__(
        self,
        *,
        max_items: int = 8,
        timeout: float = 10.0,
        opener: Callable[..., Any] = urlopen,
        ticker_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self._max_items = max_items
        self._timeout = timeout
        self._opener = opener
        self._ticker_factory = ticker_factory

    def get_news(self, symbol: str, company: str | None = None) -> list[NewsItem]:
        del company
        url = (
            "https://feeds.finance.yahoo.com/rss/2.0/headline"
            f"?s={quote_plus(symbol.upper())}&region=US&lang=en-US"
        )
        try:
            with self._opener(url, timeout=self._timeout) as response:
                payload = response.read()
        except Exception:
            logger.info("Yahoo Finance RSS lookup failed for %s; trying yfinance news", symbol)
            return self._get_yfinance_news(symbol)

        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError:
            logger.info("Yahoo Finance returned malformed RSS for %s; trying yfinance news", symbol)
            return self._get_yfinance_news(symbol)

        items: list[NewsItem] = []
        for node in root.findall("./channel/item"):
            title = _node_text(node, "title")
            link = _node_text(node, "link")
            if not title:
                continue
            items.append(
                NewsItem(
                    title=title,
                    url=link,
                    source=_node_text(node, "source") or "Yahoo Finance",
                    published_at=_parse_rss_datetime(_node_text(node, "pubDate")),
                    summary=_node_text(node, "description"),
                )
            )
            if len(items) >= self._max_items:
                break
        return items or self._get_yfinance_news(symbol)

    def _get_yfinance_news(self, symbol: str) -> list[NewsItem]:
        try:
            ticker_factory = self._ticker_factory
            if ticker_factory is None:
                import yfinance as yf

                ticker_factory = yf.Ticker
            raw_items = ticker_factory(symbol).news or []
        except Exception:
            logger.exception("yfinance news lookup failed for %s", symbol)
            return []

        items: list[NewsItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            content = raw_item.get("content")
            if not isinstance(content, dict):
                content = raw_item
            title = _dict_text(content, "title")
            if not title:
                continue
            items.append(
                NewsItem(
                    title=title,
                    url=_nested_url(content, "clickThroughUrl")
                    or _nested_url(content, "canonicalUrl")
                    or _dict_text(content, "link"),
                    source=_provider_name(content),
                    published_at=_parse_iso_datetime(
                        _dict_text(content, "displayTime") or _dict_text(content, "pubDate")
                    ),
                    summary=_dict_text(content, "summary") or _dict_text(content, "description"),
                )
            )
            if len(items) >= self._max_items:
                break
        return items


class OpenAIWebSearchNews:
    """News provider backed by OpenAI Responses web search.

    The OpenAI client is injected so QROS can run without an API key and tests
    can verify request shape with a fake client.
    """

    def __init__(
        self,
        responses: Any,
        *,
        model: str = "gpt-5.4-mini",
        max_items: int = 5,
    ) -> None:
        self._responses = responses
        self._model = model
        self._max_items = max_items

    def get_news(self, symbol: str, company: str | None = None) -> list[NewsItem]:
        query_name = f"{company} ({symbol})" if company else symbol
        try:
            response = self._responses.parse(
                model=self._model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "Find recent market-relevant news for the requested public "
                            "security. Return only sourced headlines; do not invent facts."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Return up to {self._max_items} recent headlines for {query_name}. "
                            "Focus on filings, earnings, guidance, analyst actions, products, "
                            "regulation, capital markets, and major sector catalysts."
                        ),
                    },
                ],
                tools=[{"type": "web_search"}],
                text_format=NewsFeed,
            )
        except Exception:
            logger.exception("News lookup failed for %s", symbol)
            return []

        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            return []
        if not isinstance(parsed, NewsFeed):
            return []
        return parsed.items[: self._max_items]


def _node_text(node: ElementTree.Element, tag: str) -> str | None:
    value = node.findtext(tag)
    if value is None:
        return None
    cleaned = unescape(value).strip()
    return cleaned or None


def _parse_rss_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _dict_text(mapping: dict[str, Any], key: str) -> str | None:
    value = mapping.get(key)
    if not isinstance(value, str):
        return None
    cleaned = unescape(value).strip()
    return cleaned or None


def _nested_url(mapping: dict[str, Any], key: str) -> str | None:
    value = mapping.get(key)
    if isinstance(value, dict):
        return _dict_text(value, "url")
    if isinstance(value, str):
        return unescape(value).strip() or None
    return None


def _provider_name(content: dict[str, Any]) -> str:
    provider = content.get("provider")
    if isinstance(provider, dict):
        return _dict_text(provider, "displayName") or "Yahoo Finance"
    return "Yahoo Finance"
