"""Unit tests for the research agent. No network."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd
import pytest
from sqlalchemy import select

from qros.agent.agent import AgentConfig, ResearchAgent
from qros.agent.models import Action, AnomalyScan, AnomalyType, ResearchIdea, SymbolContext
from qros.agent.providers import WarehouseContextProvider, WarehouseJournal
from qros.database.migrations import init_db
from qros.database.session import session_scope
from qros.news import NewsItem
from qros.warehouse.models import ResearchJournalEntry


@dataclass
class FakeResponse:
    """Mimics the parts of an OpenAI Responses result the agent reads."""

    output_parsed: Any = None
    output: list[Any] = field(default_factory=list)
    refusal: Any = None


class _RefusalBlock:
    type = "refusal"


def refusal_response() -> FakeResponse:
    item = type("Item", (), {"content": [_RefusalBlock()]})()
    return FakeResponse(output=[item])


@dataclass
class FakeResponses:
    """Drop-in for client.responses."""

    scan_result: AnomalyScan | None = None
    thesis_result: ResearchIdea | None = None
    refuse_scan: bool = False
    refuse_thesis: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)

    def parse(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        schema_name = kwargs["text_format"].__name__
        if schema_name == "AnomalyScan":
            if self.refuse_scan:
                return refusal_response()
            return FakeResponse(output_parsed=self.scan_result)
        if schema_name == "ResearchIdea":
            if self.refuse_thesis:
                return refusal_response()
            return FakeResponse(output_parsed=self.thesis_result)
        raise AssertionError(f"unexpected schema {schema_name}")

    @property
    def models_called(self) -> list[str]:
        return [call["model"] for call in self.calls]


class StubContext:
    def get_context(self, symbol: str) -> SymbolContext:
        return SymbolContext(
            symbol=symbol,
            current_price=100.0,
            forecast_price=110.0,
            forecast_std=5.0,
            forecast_confidence=0.7,
            vix=18.0,
            ten_year_yield=4.2,
        )


class RecordingJournal:
    def __init__(self) -> None:
        self.saved: list[ResearchIdea] = []

    def save(self, idea: ResearchIdea) -> int:
        self.saved.append(idea)
        return len(self.saved)


def make_scan(confidence: float, is_anomaly: bool = True) -> AnomalyScan:
    return AnomalyScan(
        symbol="AAPL",
        is_anomaly=is_anomaly,
        anomaly_type=AnomalyType.PRICE_BREAKOUT,
        confidence=confidence,
        catalyst="Breakout above the 52-week high on heavy volume",
        rationale="Forecast deviation is large and positive.",
    )


def make_idea(confidence: float, entry: float, target: float, stop: float) -> ResearchIdea:
    return ResearchIdea(
        symbol="AAPL",
        action=Action.LONG,
        anomaly_type=AnomalyType.PRICE_BREAKOUT,
        thesis="Momentum continuation supported by the forecast.",
        entry_price=entry,
        target_price=target,
        stop_loss=stop,
        confidence=confidence,
        rationale="Reward to risk is favourable.",
    )


def build_agent(responses: FakeResponses, journal: RecordingJournal) -> ResearchAgent:
    return ResearchAgent(
        responses=responses,
        context_provider=StubContext(),
        journal=journal,
        config=AgentConfig(),
    )


def test_high_confidence_scan_escalates_and_persists() -> None:
    responses = FakeResponses(
        scan_result=make_scan(confidence=0.8),
        thesis_result=make_idea(confidence=0.75, entry=100, target=115, stop=95),
    )
    journal = RecordingJournal()
    agent = build_agent(responses, journal)

    ideas = agent.run_watchlist(["AAPL"])

    assert len(ideas) == 1
    assert journal.saved == ideas
    assert responses.models_called == ["gpt-5.4-mini", "gpt-5.5"]


def test_low_confidence_scan_does_not_escalate() -> None:
    responses = FakeResponses(
        scan_result=make_scan(confidence=0.4),
        thesis_result=make_idea(confidence=0.9, entry=100, target=115, stop=95),
    )
    journal = RecordingJournal()
    agent = build_agent(responses, journal)

    ideas = agent.run_watchlist(["AAPL"])

    assert ideas == []
    assert journal.saved == []
    assert responses.models_called == ["gpt-5.4-mini"]


def test_not_anomaly_does_not_escalate() -> None:
    responses = FakeResponses(scan_result=make_scan(confidence=0.9, is_anomaly=False))
    agent = build_agent(responses, RecordingJournal())

    assert agent.run_watchlist(["AAPL"]) == []
    assert responses.models_called == ["gpt-5.4-mini"]


def test_scan_refusal_returns_no_idea() -> None:
    responses = FakeResponses(refuse_scan=True)
    agent = build_agent(responses, RecordingJournal())

    assert agent.run_watchlist(["AAPL"]) == []
    assert responses.models_called == ["gpt-5.4-mini"]


def test_thesis_refusal_returns_no_idea() -> None:
    responses = FakeResponses(scan_result=make_scan(confidence=0.8), refuse_thesis=True)
    journal = RecordingJournal()
    agent = build_agent(responses, journal)

    assert agent.run_watchlist(["AAPL"]) == []
    assert journal.saved == []
    assert responses.models_called == ["gpt-5.4-mini", "gpt-5.5"]


def test_idea_below_reward_risk_is_filtered() -> None:
    responses = FakeResponses(
        scan_result=make_scan(confidence=0.8),
        thesis_result=make_idea(confidence=0.8, entry=100, target=102, stop=95),
    )
    journal = RecordingJournal()
    agent = build_agent(responses, journal)

    assert agent.run_watchlist(["AAPL"]) == []
    assert journal.saved == []


def test_idea_below_confidence_floor_is_filtered() -> None:
    responses = FakeResponses(
        scan_result=make_scan(confidence=0.8),
        thesis_result=make_idea(confidence=0.5, entry=100, target=120, stop=95),
    )
    agent = build_agent(responses, RecordingJournal())

    assert agent.run_watchlist(["AAPL"]) == []


def test_one_bad_symbol_does_not_sink_the_run() -> None:
    class FlakyContext:
        def get_context(self, symbol: str) -> SymbolContext:
            if symbol == "BAD":
                raise RuntimeError("warehouse hiccup")
            return StubContext().get_context(symbol)

    responses = FakeResponses(
        scan_result=make_scan(confidence=0.8),
        thesis_result=make_idea(confidence=0.8, entry=100, target=120, stop=95),
    )
    journal = RecordingJournal()
    agent = ResearchAgent(
        responses=responses,
        context_provider=FlakyContext(),
        journal=journal,
        config=AgentConfig(),
    )

    ideas = agent.run_watchlist(["BAD", "AAPL"])

    assert len(ideas) == 1
    assert ideas[0].symbol == "AAPL"


def test_structured_output_uses_strict_schema_not_prompt() -> None:
    responses = FakeResponses(scan_result=make_scan(confidence=0.4))
    agent = build_agent(responses, RecordingJournal())
    agent.run_watchlist(["AAPL"])

    scan_call = responses.calls[0]
    assert scan_call["text_format"] is AnomalyScan
    assert scan_call["reasoning"] == {"effort": "low"}
    prompt_text = scan_call["input"][0]["content"] + scan_call["input"][1]["content"]
    assert "json" not in prompt_text.lower()


def test_reward_risk_ratio_helper() -> None:
    idea = make_idea(confidence=0.8, entry=100, target=120, stop=90)
    assert idea.reward_risk_ratio == pytest.approx(2.0)


def test_warehouse_context_fetches_yahoo_when_local_prices_missing(tmp_path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros.db'}"
    init_db(db_url)

    def fake_download(ticker: str, start: str, interval: str = "1d") -> pd.DataFrame:
        assert ticker == "JPM"
        assert start == "2020-01-01"
        assert interval == "1d"
        return pd.DataFrame(
            [
                {
                    "ticker": "JPM",
                    "date": date(2024, 1, 2),
                    "open": 99.0,
                    "high": 101.0,
                    "low": 98.0,
                    "close": 100.0,
                    "adjusted_close": 100.0,
                    "volume": 1_000_000,
                    "source": "yahoo",
                },
                {
                    "ticker": "JPM",
                    "date": date(2024, 1, 3),
                    "open": 101.0,
                    "high": 106.0,
                    "low": 100.0,
                    "close": 105.0,
                    "adjusted_close": 105.0,
                    "volume": 1_200_000,
                    "source": "yahoo",
                },
            ]
        )

    monkeypatch.setattr("qros.agent.providers.download_price_history", fake_download)

    provider = WarehouseContextProvider(db_url=db_url, live_start_date="2020-01-01")
    ctx = provider.get_context("JPM")

    assert ctx.symbol == "JPM"
    assert ctx.current_price == 105.0
    assert ctx.forecast_price == 105.0
    assert ctx.week52_high == 106.0
    assert ctx.week52_low == 98.0


def test_warehouse_context_can_disable_live_fetch(tmp_path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros.db'}"
    init_db(db_url)

    def fake_download(*args: Any, **kwargs: Any) -> pd.DataFrame:
        raise AssertionError("live fetch should be disabled")

    monkeypatch.setattr("qros.agent.providers.download_price_history", fake_download)

    provider = WarehouseContextProvider(db_url=db_url, fetch_if_missing=False)

    with pytest.raises(ValueError, match="No price history found"):
        provider.get_context("JPM")


def test_warehouse_journal_persists_news_metadata(tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros.db'}"
    init_db(db_url)
    idea = make_idea(confidence=0.8, entry=100, target=120, stop=90)
    object.__setattr__(
        idea,
        "news",
        [NewsItem(title="Apple headline", url="https://n.test/a", source="Newswire")],
    )

    entry_id = WarehouseJournal(db_url=db_url).save(idea)

    with session_scope(db_url) as session:
        entry = session.scalar(select(ResearchJournalEntry).where(ResearchJournalEntry.id == entry_id))
        assert entry is not None
        assert entry.metadata_json["news"][0]["title"] == "Apple headline"
        assert entry.metadata_json["news"][0]["url"] == "https://n.test/a"
