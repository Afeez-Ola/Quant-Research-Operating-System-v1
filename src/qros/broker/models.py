"""Broker-neutral order and account models.

These models intentionally describe intent rather than hiding broker-specific
execution details. Live adapters translate them into each venue's API payloads.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Venue(StrEnum):
    """Supported broker venues."""

    TRADING212 = "trading212"
    HYPERLIQUID = "hyperliquid"


class Environment(StrEnum):
    """Broker environment selector."""

    DEMO = "demo"
    LIVE = "live"


class Side(StrEnum):
    """Order side."""

    BUY = "buy"
    SELL = "sell"


class OrderKind(StrEnum):
    """Supported order types for v1."""

    MARKET = "market"
    LIMIT = "limit"


class OrderIntent(BaseModel):
    """A broker-neutral order request approved by a human before execution."""

    symbol: str
    side: Side
    quantity: float = Field(gt=0)
    kind: OrderKind = OrderKind.MARKET
    venue: Venue
    environment: Environment = Environment.DEMO
    limit_price: float | None = Field(default=None, gt=0)
    idempotency_key: str | None = None
    metadata: dict[str, str | float | int | bool] = Field(default_factory=dict)


class OrderResult(BaseModel):
    """Broker-neutral execution result."""

    broker_order_id: str
    symbol: str
    side: Side
    quantity: float
    status: str
    filled_quantity: float = 0.0
    average_price: float | None = None
    raw: dict[str, Any] | None = None
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Position(BaseModel):
    """Current position at a broker."""

    symbol: str
    quantity: float
    market_value: float | None = None
    average_price: float | None = None
    unrealized_pnl: float | None = None
    raw: dict[str, Any] | None = None


class AccountSummary(BaseModel):
    """Cash/equity snapshot."""

    account_id: str | None = None
    cash: float | None = None
    equity: float | None = None
    currency: str | None = None
    raw: dict[str, Any] | None = None


class Instrument(BaseModel):
    """Tradable instrument metadata."""

    symbol: str
    name: str | None = None
    currency: str | None = None
    raw: dict[str, Any] | None = None
