"""Trading 212 Public API adapter.

The adapter requires an injected HTTP client to keep imports and tests free of
network side effects. Use a ``requests.Session``-compatible object in production.
"""

from __future__ import annotations

import base64
from typing import Any

from qros.broker.base import BrokerError, IdempotencyGuard
from qros.broker.models import (
    AccountSummary,
    Environment,
    Instrument,
    OrderIntent,
    OrderKind,
    OrderResult,
    Position,
    Side,
)

_DEMO_BASE_URL = "https://demo.trading212.com/api/v0"
_LIVE_BASE_URL = "https://live.trading212.com/api/v0"


class Trading212Adapter:
    """Trading 212 adapter with explicit client injection."""

    def __init__(
        self,
        *,
        api_key: str,
        api_secret: str,
        http: Any,
        environment: Environment = Environment.DEMO,
        base_url: str | None = None,
        idempotency: IdempotencyGuard | None = None,
    ) -> None:
        if not api_key or not api_secret:
            raise BrokerError("Trading 212 credentials are required")
        self._http = http
        self._base_url = (base_url or _base_url_for(environment)).rstrip("/")
        token = base64.b64encode(f"{api_key}:{api_secret}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }
        self._idempotency = idempotency or IdempotencyGuard()

    def list_instruments(self) -> list[Instrument]:
        data = self._request("GET", "/equity/metadata/instruments")
        return [
            Instrument(
                symbol=str(row.get("ticker") or row.get("symbol")),
                name=row.get("name"),
                currency=row.get("currencyCode") or row.get("currency"),
                raw=row,
            )
            for row in data
            if row.get("ticker") or row.get("symbol")
        ]

    def get_account(self) -> AccountSummary:
        data = self._request("GET", "/equity/account/summary")
        cash = data.get("cash") or {}
        investments = data.get("investments") or {}
        return AccountSummary(
            account_id=str(data["id"]) if data.get("id") is not None else None,
            cash=_float_or_none(cash.get("availableToTrade") or cash.get("free")),
            equity=_float_or_none(data.get("totalValue") or investments.get("currentValue")),
            currency=data.get("currency") or data.get("currencyCode"),
            raw=data,
        )

    def list_positions(self) -> list[Position]:
        data = self._request("GET", "/equity/positions")
        positions: list[Position] = []
        for row in data:
            symbol = _position_symbol(row)
            quantity = _float_or_none(row.get("quantity")) or 0.0
            if not symbol or quantity == 0:
                continue
            wallet = row.get("walletImpact") or {}
            positions.append(
                Position(
                    symbol=str(symbol),
                    quantity=quantity,
                    market_value=_float_or_none(
                        wallet.get("currentValue") or row.get("value") or row.get("marketValue")
                    ),
                    average_price=_float_or_none(
                        row.get("averagePricePaid") or row.get("averagePrice")
                    ),
                    unrealized_pnl=_float_or_none(
                        wallet.get("unrealizedProfitLoss")
                        or row.get("ppl")
                        or row.get("unrealizedPnl")
                    ),
                    raw=row,
                )
            )
        return positions

    def place_order(self, order: OrderIntent) -> OrderResult:
        def submit() -> OrderResult:
            endpoint = (
                "/equity/orders/market" if order.kind == OrderKind.MARKET else "/equity/orders/limit"
            )
            payload: dict[str, Any] = {
                "ticker": order.symbol,
                "quantity": _signed_quantity(order),
            }
            if order.kind == OrderKind.LIMIT:
                if order.limit_price is None:
                    raise BrokerError("Limit orders require limit_price")
                payload["limitPrice"] = order.limit_price
            data = self._request(
                "POST",
                endpoint,
                json=payload,
                extra_headers=(
                    {"Idempotency-Key": order.idempotency_key}
                    if order.idempotency_key
                    else None
                ),
            )
            average_price = _float_or_none(data.get("averagePrice"))
            filled_quantity = _float_or_none(data.get("filledQuantity")) or 0.0
            filled_value = _float_or_none(data.get("filledValue"))
            if average_price is None and filled_value is not None and filled_quantity:
                average_price = filled_value / filled_quantity
            return OrderResult(
                broker_order_id=str(data.get("id") or data.get("orderId") or ""),
                symbol=order.symbol,
                side=order.side,
                quantity=order.quantity,
                status=str(data.get("status") or "submitted"),
                filled_quantity=filled_quantity,
                average_price=average_price,
                raw=data,
            )

        return self._idempotency.run(order, submit)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        headers = self._headers | (extra_headers or {})
        try:
            response = self._http.request(
                method,
                f"{self._base_url}{path}",
                headers=headers,
                json=json,
            )
        except Exception as exc:
            raise BrokerError(f"Trading 212 request failed before response: {exc}") from exc
        if getattr(response, "status_code", 500) >= 400:
            raise BrokerError(f"Trading 212 request failed: {response.status_code} {response.text}")
        try:
            return response.json()
        except Exception as exc:
            raise BrokerError("Trading 212 returned a non-JSON response") from exc


def _base_url_for(environment: Environment) -> str:
    return _LIVE_BASE_URL if environment == Environment.LIVE else _DEMO_BASE_URL


def _signed_quantity(order: OrderIntent) -> float:
    """Trading 212 uses signed quantity: positive buy, negative sell."""

    return order.quantity if order.side == Side.BUY else -order.quantity


def _position_symbol(row: dict[str, Any]) -> str | None:
    instrument = row.get("instrument")
    if isinstance(instrument, dict):
        ticker = instrument.get("ticker") or instrument.get("symbol")
        if ticker:
            return str(ticker)
    ticker = row.get("ticker") or row.get("symbol")
    return str(ticker) if ticker else None


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
