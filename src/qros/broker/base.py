"""Broker interfaces and idempotency helpers.

Adapters are intentionally protocol-based so live SDK/API clients can be
injected in production while tests use fakes with no network access.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from qros.broker.models import AccountSummary, Instrument, OrderIntent, OrderResult, Position


class BrokerError(RuntimeError):
    """Raised when a broker adapter cannot complete a requested operation."""


class BrokerAdapter(Protocol):
    """Small common surface for broker adapters."""

    def list_instruments(self) -> list[Instrument]: ...

    def get_account(self) -> AccountSummary: ...

    def list_positions(self) -> list[Position]: ...

    def place_order(self, order: OrderIntent) -> OrderResult: ...


class IdempotencyStore(Protocol):
    """Tracks submitted idempotency keys."""

    def get(self, key: str) -> OrderResult | None: ...

    def put(self, key: str, result: OrderResult) -> None: ...


class InMemoryIdempotencyStore:
    """Process-local idempotency store for tests and local runs."""

    def __init__(self) -> None:
        self._results: dict[str, OrderResult] = {}

    def get(self, key: str) -> OrderResult | None:
        return self._results.get(key)

    def put(self, key: str, result: OrderResult) -> None:
        self._results[key] = result


class IdempotencyGuard:
    """Prevents duplicate order submission for the same idempotency key."""

    def __init__(self, store: IdempotencyStore | None = None) -> None:
        self._store = store or InMemoryIdempotencyStore()

    def run(self, order: OrderIntent, submit: Callable[[], OrderResult]) -> OrderResult:
        key = order.idempotency_key
        if not key:
            return submit()
        existing = self._store.get(key)
        if existing is not None:
            return existing
        result = submit()
        self._store.put(key, result)
        return result
