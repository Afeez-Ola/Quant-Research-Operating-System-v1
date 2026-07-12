"""Safe broker integration primitives for QROS."""

from qros.broker.approval import (
    ApprovalGate,
    ApprovalStatus,
    InMemoryPendingStore,
    PendingOrder,
    shares_for_weight,
    whole_shares_for_weight,
)
from qros.broker.base import BrokerAdapter, BrokerError, IdempotencyGuard, InMemoryIdempotencyStore
from qros.broker.factory import (
    create_trading212_adapter,
    load_trading212_environment,
    trading212_credentials_configured,
)
from qros.broker.models import (
    AccountSummary,
    Environment,
    Instrument,
    OrderIntent,
    OrderKind,
    OrderResult,
    Position,
    Side,
    Venue,
)

__all__ = [
    "AccountSummary",
    "ApprovalGate",
    "ApprovalStatus",
    "BrokerAdapter",
    "BrokerError",
    "create_trading212_adapter",
    "Environment",
    "IdempotencyGuard",
    "InMemoryIdempotencyStore",
    "InMemoryPendingStore",
    "Instrument",
    "load_trading212_environment",
    "OrderIntent",
    "OrderKind",
    "OrderResult",
    "PendingOrder",
    "Position",
    "Side",
    "trading212_credentials_configured",
    "Venue",
    "shares_for_weight",
    "whole_shares_for_weight",
]
