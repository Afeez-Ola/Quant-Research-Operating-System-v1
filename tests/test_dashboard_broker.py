"""Dashboard journal and broker UI helpers."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
import streamlit as st

from qros.agent.models import Action, AnomalyType, ResearchIdea
from qros.broker.approval import ApprovalGate, ApprovalStatus
from qros.broker.base import BrokerError
from qros.broker.models import OrderIntent, OrderResult
from qros.dashboard import broker_ui
from qros.dashboard.journal_utils import journal_entry_to_idea


@dataclass
class FakeJournalEntry:
    symbol: str
    action: str
    thesis: str
    rationale: str
    confidence: float
    anomaly_type: str
    status: str = "open"
    metadata_json: dict[str, float] = field(default_factory=dict)


def make_idea(action: Action = Action.LONG) -> ResearchIdea:
    return ResearchIdea(
        symbol="AAPL",
        action=action,
        anomaly_type=AnomalyType.PRICE_BREAKOUT,
        thesis="Momentum setup.",
        entry_price=100.0,
        target_price=120.0,
        stop_loss=90.0,
        confidence=0.75,
        rationale="Forecast and price action agree.",
    )


@dataclass
class FakeBroker:
    orders: list[OrderIntent] = field(default_factory=list)

    def list_instruments(self) -> list[object]:
        return []

    def get_account(self) -> None:
        return None

    def list_positions(self) -> list[object]:
        return []

    def place_order(self, order: OrderIntent) -> OrderResult:
        self.orders.append(order)
        return OrderResult(
            broker_order_id="order-1",
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            status="submitted",
        )


class FakeTrading212Broker:
    def get_account(self) -> None:
        raise BrokerError("Trading 212 request failed: 403")

    def list_positions(self) -> list[object]:
        return ["position"]


def test_journal_entry_to_idea_maps_metadata() -> None:
    entry = FakeJournalEntry(
        symbol="AAPL",
        action=Action.LONG.value,
        thesis="Breakout setup.",
        rationale="Forecast agrees with price action.",
        confidence=0.8,
        anomaly_type=AnomalyType.PRICE_BREAKOUT.value,
        metadata_json={
            "entry_price": 100.0,
            "target_price": 120.0,
            "stop_loss": 90.0,
        },
    )

    idea = journal_entry_to_idea(entry)

    assert idea.symbol == "AAPL"
    assert idea.action == Action.LONG
    assert idea.entry_price == pytest.approx(100.0)
    assert idea.reward_risk_ratio == pytest.approx(2.0)


def test_approval_gate_list_processed_returns_recent_orders() -> None:
    gate = ApprovalGate(FakeBroker())
    pending = gate.submit_idea(make_idea(), quantity=1)
    gate.approve(pending.id)
    rejected = gate.submit_idea(make_idea(Action.SHORT), quantity=1)
    gate.reject(rejected.id)

    processed = gate.list_processed(limit=5)

    assert len(processed) == 2
    assert {order.status for order in processed} == {
        ApprovalStatus.EXECUTED,
        ApprovalStatus.REJECTED,
    }


def test_trading212_snapshot_keeps_positions_when_account_summary_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    st.session_state.clear()
    monkeypatch.setattr(
        "qros.dashboard.broker_ui.create_trading212_adapter",
        lambda: FakeTrading212Broker(),
    )

    broker_ui._load_trading212_snapshot()

    snapshot = st.session_state["t212_snapshot"]
    assert snapshot["account"].cash is None
    assert snapshot["positions"] == ["position"]
    assert "account summary was blocked" in snapshot["warning"]
