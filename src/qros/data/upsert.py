"""Dialect-aware warehouse upsert helpers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from qros.warehouse.models import (
    Feature,
    Fundamental,
    MacroIndicator,
    OhlcvCandle,
    Symbol,
)

SQLITE_MAX_BOUND_PARAMETERS = 900


def upsert_symbols(session: Session, rows: Sequence[dict[str, Any]]) -> int:
    return _upsert(
        session,
        Symbol,
        rows,
        index_elements=["ticker", "source"],
        update_columns=["name", "asset_class", "exchange", "sector", "currency", "updated_at"],
    )


def upsert_candles(session: Session, rows: Sequence[dict[str, Any]]) -> int:
    return _upsert(
        session,
        OhlcvCandle,
        rows,
        index_elements=["symbol_id", "timestamp", "interval", "source"],
        update_columns=[
            "open",
            "high",
            "low",
            "close",
            "adjusted_close",
            "volume",
            "quality_flag",
            "updated_at",
        ],
    )


def upsert_fundamentals(session: Session, rows: Sequence[dict[str, Any]]) -> int:
    return _upsert(
        session,
        Fundamental,
        rows,
        index_elements=["symbol_id", "period_end", "metric"],
        update_columns=["value", "source", "updated_at"],
    )


def upsert_macro(session: Session, rows: Sequence[dict[str, Any]]) -> int:
    return _upsert(
        session,
        MacroIndicator,
        rows,
        index_elements=["series_id", "date", "source"],
        update_columns=["name", "value", "quality_flag", "updated_at"],
    )


def upsert_features(session: Session, rows: Sequence[dict[str, Any]]) -> int:
    return _upsert(
        session,
        Feature,
        rows,
        index_elements=["symbol_id", "date", "name"],
        update_columns=["value", "quality_flag", "updated_at"],
    )


def _upsert(
    session: Session,
    model: type[Any],
    rows: Sequence[dict[str, Any]],
    *,
    index_elements: list[str],
    update_columns: list[str],
) -> int:
    if not rows:
        return 0
    bind = session.get_bind()
    dialect = bind.dialect.name
    table = model.__table__
    total = 0
    statement: Any
    for row_batch in _batch_rows(rows, dialect):
        if dialect == "sqlite":
            statement = sqlite_insert(table).values(row_batch)
        elif dialect == "postgresql":
            statement = postgresql_insert(table).values(row_batch)
        else:
            for row in row_batch:
                session.merge(model(**row))
            total += len(row_batch)
            continue

        excluded = statement.excluded
        statement = statement.on_conflict_do_update(
            index_elements=index_elements,
            set_={column: getattr(excluded, column) for column in update_columns},
        )
        session.execute(statement)
        total += len(row_batch)
    return total


def _batch_rows(rows: Sequence[dict[str, Any]], dialect: str) -> Iterable[list[dict[str, Any]]]:
    if dialect != "sqlite":
        yield list(rows)
        return
    columns_per_row = max(len(rows[0]), 1)
    batch_size = max(SQLITE_MAX_BOUND_PARAMETERS // columns_per_row, 1)
    for index in range(0, len(rows), batch_size):
        yield list(rows[index : index + batch_size])
