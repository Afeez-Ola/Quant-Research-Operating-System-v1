"""Broker safety tests. No network."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any

import pytest

import qros.broker.factory as broker_factory
from qros.agent.models import Action, AnomalyType, ResearchIdea
from qros.broker.approval import ApprovalGate, ApprovalStatus, shares_for_weight
from qros.broker.base import BrokerError, IdempotencyGuard
from qros.broker.factory import create_trading212_adapter, trading212_credentials_configured
from qros.broker.hyperliquid import HyperliquidAdapter
from qros.broker.models import Environment, OrderIntent, OrderResult, Side, Venue
from qros.broker.service import format_account_summary, trading212_ticker_to_symbol
from qros.broker.trading212 import Trading212Adapter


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

    def list_instruments(self) -> list[Any]:
        return []

    def get_account(self) -> Any:
        return None

    def list_positions(self) -> list[Any]:
        return []

    def place_order(self, order: OrderIntent) -> OrderResult:
        self.orders.append(order)
        return OrderResult(
            broker_order_id=f"order-{len(self.orders)}",
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            status="submitted",
        )


def test_approval_gate_submits_pending_without_executing() -> None:
    broker = FakeBroker()
    gate = ApprovalGate(broker)

    pending = gate.submit_idea(make_idea(), quantity=2)

    assert pending.status == ApprovalStatus.PENDING
    assert pending.order.side == Side.BUY
    assert broker.orders == []


def test_approval_gate_approve_executes_once() -> None:
    broker = FakeBroker()
    gate = ApprovalGate(broker)
    pending = gate.submit_idea(make_idea(), quantity=2)

    result = gate.approve(pending.id)

    assert result.status == "submitted"
    assert len(broker.orders) == 1
    with pytest.raises(ValueError, match="not pending"):
        gate.approve(pending.id)
    assert len(broker.orders) == 1


def test_approval_gate_rejects_hold_and_maps_short_to_sell() -> None:
    gate = ApprovalGate(FakeBroker())

    with pytest.raises(ValueError, match="HOLD"):
        gate.submit_idea(make_idea(Action.HOLD), quantity=1)

    pending = gate.submit_idea(make_idea(Action.SHORT), quantity=1)
    assert pending.order.side == Side.SELL


def test_shares_for_weight_validates_and_calculates_fractional_shares() -> None:
    assert shares_for_weight(10_000, 0.25, 50) == pytest.approx(50.0)
    with pytest.raises(ValueError):
        shares_for_weight(0, 0.25, 50)


def test_idempotency_guard_returns_existing_result() -> None:
    guard = IdempotencyGuard()
    order = OrderIntent(
        symbol="AAPL",
        side=Side.BUY,
        quantity=1,
        venue=Venue.TRADING212,
        idempotency_key="same-order",
    )
    calls = 0

    def submit() -> OrderResult:
        nonlocal calls
        calls += 1
        return OrderResult(
            broker_order_id="abc",
            symbol="AAPL",
            side=Side.BUY,
            quantity=1,
            status="submitted",
        )

    assert guard.run(order, submit).broker_order_id == "abc"
    assert guard.run(order, submit).broker_order_id == "abc"
    assert calls == 1


class FakeResponse:
    def __init__(self, payload: Any, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self) -> Any:
        return self._payload


class FakeHttp:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, Any] | None,
    ) -> FakeResponse:
        self.calls.append({"method": method, "url": url, "headers": headers, "json": json})
        if url.endswith("/equity/account/summary"):
            return FakeResponse(
                {
                    "id": 12345678,
                    "currency": "GBP",
                    "totalValue": 150.0,
                    "cash": {"availableToTrade": 100.0},
                    "investments": {"unrealizedProfitLoss": 12.5},
                }
            )
        if url.endswith("/equity/positions"):
            return FakeResponse(
                [
                    {
                        "quantity": 2,
                        "averagePricePaid": 50.0,
                        "instrument": {"ticker": "AAPL_US_EQ"},
                        "walletImpact": {"currentValue": 110.0, "unrealizedProfitLoss": 10.0},
                    }
                ]
            )
        return FakeResponse(
            {
                "id": "t212-1",
                "status": "FILLED",
                "filledQuantity": "1",
                "averagePrice": "100.25",
            }
        )


def test_trading212_adapter_builds_basic_auth_and_market_order_payload() -> None:
    http = FakeHttp()
    adapter = Trading212Adapter(
        api_key="key",
        api_secret="secret",
        http=http,
        environment=Environment.DEMO,
    )
    order = OrderIntent(
        symbol="AAPL_US_EQ",
        side=Side.BUY,
        quantity=1,
        venue=Venue.TRADING212,
        idempotency_key="idem-1",
    )

    result = adapter.place_order(order)

    call = http.calls[0]
    expected_token = base64.b64encode(b"key:secret").decode()
    assert call["method"] == "POST"
    assert call["url"].endswith("/equity/orders/market")
    assert call["headers"]["Authorization"] == f"Basic {expected_token}"
    assert call["headers"]["Idempotency-Key"] == "idem-1"
    assert call["json"] == {"ticker": "AAPL_US_EQ", "quantity": 1.0}
    assert result.status == "FILLED"
    assert result.average_price == pytest.approx(100.25)


def test_trading212_adapter_maps_sell_orders_to_negative_quantity() -> None:
    http = FakeHttp()
    adapter = Trading212Adapter(
        api_key="key",
        api_secret="secret",
        http=http,
        environment=Environment.DEMO,
    )
    order = OrderIntent(
        symbol="AAPL_US_EQ",
        side=Side.SELL,
        quantity=2,
        venue=Venue.TRADING212,
    )

    adapter.place_order(order)

    assert http.calls[0]["json"] == {"ticker": "AAPL_US_EQ", "quantity": -2.0}


def test_trading212_adapter_parses_account_summary_and_positions() -> None:
    http = FakeHttp()
    adapter = Trading212Adapter(
        api_key="key",
        api_secret="secret",
        http=http,
        environment=Environment.DEMO,
    )

    account = adapter.get_account()
    positions = adapter.list_positions()

    assert account.account_id == "12345678"
    assert account.currency == "GBP"
    assert account.cash == pytest.approx(100.0)
    assert account.equity == pytest.approx(150.0)
    assert len(positions) == 1
    assert positions[0].symbol == "AAPL_US_EQ"
    assert positions[0].market_value == pytest.approx(110.0)


def test_trading212_factory_requires_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QROS_DISABLE_DOTENV", "1")
    monkeypatch.setattr(broker_factory, "_ENV_LOADED", False)
    monkeypatch.delenv("TRADING212_API_KEY", raising=False)
    monkeypatch.delenv("TRADING212_API_SECRET", raising=False)
    with pytest.raises(BrokerError, match="credentials missing"):
        create_trading212_adapter()


def test_trading212_credentials_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QROS_DISABLE_DOTENV", "1")
    monkeypatch.setattr(broker_factory, "_ENV_LOADED", False)
    monkeypatch.delenv("TRADING212_API_KEY", raising=False)
    monkeypatch.delenv("TRADING212_API_SECRET", raising=False)
    assert trading212_credentials_configured() is False
    monkeypatch.setenv("TRADING212_API_KEY", "key")
    monkeypatch.setenv("TRADING212_API_SECRET", "secret")
    assert trading212_credentials_configured() is True


def test_trading212_ticker_to_symbol_and_account_formatting() -> None:
    assert trading212_ticker_to_symbol("AAPL_US_EQ") == "AAPL"
    summary = format_account_summary(
        Trading212Adapter(
            api_key="key",
            api_secret="secret",
            http=FakeHttp(),
            environment=Environment.DEMO,
        ).get_account()
    )
    assert "Account ID: 12345678" in summary
    assert "Cash (available): 100.0" in summary


class FakeInfo:
    def meta(self) -> dict[str, Any]:
        return {"universe": [{"name": "BTC"}, {"name": "ETH"}]}

    def user_state(self, account: str) -> dict[str, Any]:
        assert account == "0xabc"
        return {
            "marginSummary": {"accountValue": "1000"},
            "assetPositions": [
                {"position": {"coin": "BTC", "szi": "0.2", "entryPx": "60000"}},
                {"position": {"coin": "ETH", "szi": "0"}},
            ],
        }


class FakeExchange:
    def market_open(self, symbol: str, is_buy: bool, quantity: float) -> dict[str, Any]:
        assert (symbol, is_buy, quantity) == ("BTC", True, 0.1)
        return {
            "response": {
                "data": {
                    "statuses": [
                        {"filled": {"oid": 42, "totalSz": "0.1", "avgPx": "61000"}}
                    ]
                }
            }
        }


def test_hyperliquid_adapter_parses_positions_and_market_fill() -> None:
    adapter = HyperliquidAdapter(info=FakeInfo(), exchange=FakeExchange(), account_address="0xabc")

    positions = adapter.list_positions()
    result = adapter.place_order(
        OrderIntent(symbol="BTC", side=Side.BUY, quantity=0.1, venue=Venue.HYPERLIQUID)
    )

    assert len(positions) == 1
    assert positions[0].symbol == "BTC"
    assert result.status == "filled"
    assert result.broker_order_id == "42"
    assert result.average_price == pytest.approx(61_000)
