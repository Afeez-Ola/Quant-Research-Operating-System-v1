"""Human approval gate for broker orders.

The research agent may produce ideas, but this module is the safety boundary:
ideas become pending orders first, and only an explicit approval call can send
an order to a broker adapter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from qros.agent.models import Action, ResearchIdea
from qros.broker.base import BrokerAdapter
from qros.broker.models import Environment, OrderIntent, OrderKind, OrderResult, Side, Venue


class ApprovalStatus(StrEnum):
    """Lifecycle state for a pending order."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"


@dataclass
class PendingOrder:
    """An order awaiting human review."""

    id: str
    idea: ResearchIdea
    order: OrderIntent
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    result: OrderResult | None = None


class PendingStore:
    """Storage protocol for pending orders."""

    def add(self, pending: PendingOrder) -> None:
        raise NotImplementedError

    def get(self, pending_id: str) -> PendingOrder:
        raise NotImplementedError

    def update(self, pending: PendingOrder) -> None:
        raise NotImplementedError

    def list(self, status: ApprovalStatus | None = None) -> list[PendingOrder]:
        raise NotImplementedError


class InMemoryPendingStore(PendingStore):
    """Process-local pending-order store for safe local use and tests."""

    def __init__(self) -> None:
        self._orders: dict[str, PendingOrder] = {}

    def add(self, pending: PendingOrder) -> None:
        self._orders[pending.id] = pending

    def get(self, pending_id: str) -> PendingOrder:
        try:
            return self._orders[pending_id]
        except KeyError as exc:
            raise KeyError(f"Unknown pending order: {pending_id}") from exc

    def update(self, pending: PendingOrder) -> None:
        self._orders[pending.id] = pending

    def list(self, status: ApprovalStatus | None = None) -> list[PendingOrder]:
        orders = list(self._orders.values())
        if status is None:
            return orders
        return [order for order in orders if order.status == status]


def shares_for_weight(portfolio_value: float, target_weight: float, price: float) -> float:
    """Convert a target portfolio weight into fractional shares."""

    if portfolio_value <= 0:
        raise ValueError("portfolio_value must be positive")
    if not 0 < target_weight <= 1:
        raise ValueError("target_weight must be in (0, 1]")
    if price <= 0:
        raise ValueError("price must be positive")
    return portfolio_value * target_weight / price


def whole_shares_for_weight(portfolio_value: float, target_weight: float, price: float) -> int:
    """Convert a target weight into long-only whole shares."""

    return int(shares_for_weight(portfolio_value, target_weight, price))


class ApprovalGate:
    """Queues research ideas and sends only human-approved orders."""

    def __init__(
        self,
        broker: BrokerAdapter,
        *,
        store: PendingStore | None = None,
        venue: Venue = Venue.TRADING212,
        environment: Environment = Environment.DEMO,
    ) -> None:
        self._broker = broker
        self._store = store or InMemoryPendingStore()
        self._venue = venue
        self._environment = environment

    def submit_idea(
        self,
        idea: ResearchIdea,
        *,
        quantity: float,
        kind: OrderKind = OrderKind.MARKET,
        limit_price: float | None = None,
    ) -> PendingOrder:
        """Create a pending order from a research idea; does not execute it."""

        if idea.action == Action.HOLD:
            raise ValueError("HOLD ideas cannot be submitted for execution")
        side = Side.BUY if idea.action == Action.LONG else Side.SELL
        pending_id = str(uuid4())
        order = OrderIntent(
            symbol=idea.symbol,
            side=side,
            quantity=quantity,
            kind=kind,
            venue=self._venue,
            environment=self._environment,
            limit_price=limit_price,
            idempotency_key=f"qros:{pending_id}",
            metadata={"research_confidence": idea.confidence},
        )
        pending = PendingOrder(id=pending_id, idea=idea, order=order)
        self._store.add(pending)
        return pending

    def approve(self, pending_id: str) -> OrderResult:
        """Execute one pending order after explicit human approval."""

        pending = self._store.get(pending_id)
        if pending.status != ApprovalStatus.PENDING:
            raise ValueError(f"Order {pending_id} is not pending")
        pending.status = ApprovalStatus.APPROVED
        pending.approved_at = datetime.now(UTC)
        result = self._broker.place_order(pending.order)
        pending.status = ApprovalStatus.EXECUTED
        pending.result = result
        self._store.update(pending)
        return result

    def reject(self, pending_id: str) -> PendingOrder:
        """Reject one pending order without sending it to the broker."""

        pending = self._store.get(pending_id)
        if pending.status != ApprovalStatus.PENDING:
            raise ValueError(f"Order {pending_id} is not pending")
        pending.status = ApprovalStatus.REJECTED
        pending.rejected_at = datetime.now(UTC)
        self._store.update(pending)
        return pending

    def list_pending(self) -> list[PendingOrder]:
        """List orders still awaiting approval."""

        return self._store.list(ApprovalStatus.PENDING)

    def list_processed(self, limit: int = 5) -> list[PendingOrder]:
        """List recently approved, rejected, or executed orders."""

        orders = self._store.list()
        processed = [
            order
            for order in orders
            if order.status in {
                ApprovalStatus.APPROVED,
                ApprovalStatus.REJECTED,
                ApprovalStatus.EXECUTED,
            }
        ]
        return processed[-limit:]
