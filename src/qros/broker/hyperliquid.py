"""Hyperliquid adapter with SDK object injection.

The official SDK can be injected by callers, but tests can pass simple fakes.
"""

from __future__ import annotations

from typing import Any

from qros.broker.base import BrokerError, IdempotencyGuard
from qros.broker.models import (
    AccountSummary,
    Instrument,
    OrderIntent,
    OrderKind,
    OrderResult,
    Position,
    Side,
)


class HyperliquidAdapter:
    """Adapter for Hyperliquid spot/perp-style market data and orders."""

    def __init__(
        self,
        *,
        info: Any,
        exchange: Any,
        account_address: str,
        idempotency: IdempotencyGuard | None = None,
    ) -> None:
        if not account_address:
            raise BrokerError("Hyperliquid account_address is required")
        self._info = info
        self._exchange = exchange
        self._account_address = account_address
        self._idempotency = idempotency or IdempotencyGuard()

    def list_instruments(self) -> list[Instrument]:
        meta = self._info.meta()
        universe = meta.get("universe", []) if isinstance(meta, dict) else []
        return [
            Instrument(symbol=str(row.get("name")), name=row.get("name"), raw=row)
            for row in universe
            if row.get("name")
        ]

    def get_account(self) -> AccountSummary:
        state = self._info.user_state(self._account_address)
        margin = state.get("marginSummary", {}) if isinstance(state, dict) else {}
        return AccountSummary(
            account_id=self._account_address,
            cash=_float_or_none(margin.get("accountValue")),
            equity=_float_or_none(margin.get("accountValue")),
            raw=state,
        )

    def list_positions(self) -> list[Position]:
        state = self._info.user_state(self._account_address)
        rows = state.get("assetPositions", []) if isinstance(state, dict) else []
        positions: list[Position] = []
        for row in rows:
            position = row.get("position", row)
            quantity = _float_or_none(position.get("szi")) or 0.0
            if quantity == 0:
                continue
            symbol = position.get("coin") or position.get("symbol")
            if not symbol:
                continue
            positions.append(
                Position(
                    symbol=str(symbol),
                    quantity=quantity,
                    market_value=_float_or_none(position.get("positionValue")),
                    average_price=_float_or_none(position.get("entryPx")),
                    unrealized_pnl=_float_or_none(position.get("unrealizedPnl")),
                    raw=row,
                )
            )
        return positions

    def place_order(self, order: OrderIntent) -> OrderResult:
        def submit() -> OrderResult:
            is_buy = order.side == Side.BUY
            if order.kind == OrderKind.MARKET:
                response = self._exchange.market_open(order.symbol, is_buy, order.quantity)
            else:
                if order.limit_price is None:
                    raise BrokerError("Limit orders require limit_price")
                response = self._exchange.order(
                    order.symbol,
                    is_buy,
                    order.quantity,
                    order.limit_price,
                    {"limit": {"tif": "Gtc"}},
                )
            return _parse_order_result(response, order)

        return self._idempotency.run(order, submit)


def _parse_order_result(response: Any, order: OrderIntent) -> OrderResult:
    status = "submitted"
    broker_order_id = ""
    filled_quantity = 0.0
    average_price = None

    raw_status = response.get("response", {}).get("data", {}).get("statuses", []) if isinstance(response, dict) else []
    if raw_status:
        first = raw_status[0]
        if "filled" in first:
            fill = first["filled"]
            status = "filled"
            broker_order_id = str(fill.get("oid") or "")
            filled_quantity = _float_or_none(fill.get("totalSz")) or order.quantity
            average_price = _float_or_none(fill.get("avgPx"))
        elif "resting" in first:
            rest = first["resting"]
            status = "resting"
            broker_order_id = str(rest.get("oid") or "")

    return OrderResult(
        broker_order_id=broker_order_id,
        symbol=order.symbol,
        side=order.side,
        quantity=order.quantity,
        status=status,
        filled_quantity=filled_quantity,
        average_price=average_price,
        raw=response if isinstance(response, dict) else {"response": response},
    )


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
