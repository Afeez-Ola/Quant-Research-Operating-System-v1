"""Warehouse ingestion services for prices, fundamentals, and macro data."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from qros.data.sources import (
    AutoFredMacroSource,
    FredCsvMacroSource,
    FundamentalSource,
    MacroSource,
    OHLCVSource,
    YFinanceFundamentalSource,
    YFinanceOHLCVSource,
)
from qros.data.upsert import upsert_candles, upsert_fundamentals, upsert_macro, upsert_symbols
from qros.data.validation import (
    DataValidationError,
    FundamentalRow,
    MacroRow,
    OhlcvBatch,
    OhlcvRow,
)
from qros.database.session import session_scope
from qros.warehouse.models import Symbol

logger = logging.getLogger(__name__)

FRED_SERIES: dict[str, tuple[str, str]] = {
    "VIX": ("VIXCLS", "CBOE Volatility Index: VIX"),
    "US10Y": ("DGS10", "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity"),
}


def backfill_prices(
    tickers: Iterable[str],
    *,
    start: str,
    interval: str = "1d",
    db_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
    source: OHLCVSource | None = None,
) -> int:
    """Backfill daily OHLCV into the warehouse."""

    return _ingest_prices(
        tickers,
        start=date.fromisoformat(start),
        interval=interval,
        db_url=db_url,
        session_factory=session_factory,
        source=source or YFinanceOHLCVSource(),
    )


def update_prices(
    tickers: Iterable[str],
    *,
    start: str,
    interval: str = "1d",
    db_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
    source: OHLCVSource | None = None,
) -> int:
    """Update daily OHLCV from a caller-supplied start date."""

    return _ingest_prices(
        tickers,
        start=date.fromisoformat(start),
        interval=interval,
        db_url=db_url,
        session_factory=session_factory,
        source=source or YFinanceOHLCVSource(),
    )


def update_fundamentals(
    tickers: Iterable[str],
    *,
    as_of: date | None = None,
    db_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
    source: FundamentalSource | None = None,
) -> int:
    """Fetch company fundamentals and next earnings dates into the warehouse."""

    source = source or YFinanceFundamentalSource()
    rows: list[FundamentalRow] = []
    as_of_date = as_of or date.today()
    for ticker in tickers:
        try:
            rows.extend(_validate_fundamentals(source.fetch(ticker, as_of=as_of_date), ticker))
        except Exception:
            logger.exception("Failed to fetch fundamentals for %s", ticker)
    if not rows:
        return 0

    with _session_context(db_url, session_factory) as session:
        symbol_ids = ensure_symbols(
            session,
            [
                {
                    "ticker": row.ticker,
                    "name": row.ticker,
                    "asset_class": "unknown",
                    "source": "yahoo",
                }
                for row in rows
            ],
        )
        return upsert_fundamentals(
            session,
            [
                {
                    "symbol_id": symbol_ids[row.ticker],
                    "period_end": row.period_end,
                    "metric": row.metric,
                    "value": row.value,
                    "source": row.source,
                }
                for row in rows
            ],
        )


def update_macro(
    *,
    start: str | None = None,
    db_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
    source: MacroSource | None = None,
) -> int:
    """Fetch VIX and US 10Y yield from FRED-compatible macro source."""

    source = source or AutoFredMacroSource()
    start_date = date.fromisoformat(start) if start is not None else None
    rows: list[MacroRow] = []
    for qros_name, (fred_id, display_name) in FRED_SERIES.items():
        rows.extend(
            _validate_macro(
                source.fetch(fred_id, series_id=qros_name, name=display_name, start=start_date),
                qros_name,
            )
        )

    with _session_context(db_url, session_factory) as session:
        return upsert_macro(
            session,
            [
                {
                    "series_id": row.series_id,
                    "name": row.name,
                    "date": row.date,
                    "value": row.value,
                    "source": row.source,
                    "quality_flag": "ok",
                }
                for row in rows
            ],
        )


def fetch_fred_csv(fred_series_id: str) -> list[MacroRow]:
    """Fetch a FRED series with its source name as the temporary series id."""

    return FredCsvMacroSource().fetch(
        fred_series_id,
        series_id=fred_series_id,
        name=fred_series_id,
        start=None,
    )


def ensure_symbols(session: Session, rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Upsert symbols and return ticker to symbol_id mapping."""

    unique: dict[str, dict[str, Any]] = {}
    for row in rows:
        ticker = str(row["ticker"])
        unique[ticker] = {
            "ticker": ticker,
            "name": row.get("name") or ticker,
            "asset_class": row.get("asset_class") or "unknown",
            "exchange": row.get("exchange"),
            "sector": row.get("sector"),
            "currency": row.get("currency"),
            "source": row.get("source") or "yahoo",
            "updated_at": datetime.now(UTC).replace(tzinfo=None),
        }
    upsert_symbols(session, list(unique.values()))
    result = session.execute(
        select(Symbol.id, Symbol.ticker).where(
            Symbol.ticker.in_(unique.keys()),
            Symbol.source == "yahoo",
        )
    )
    return {ticker: symbol_id for symbol_id, ticker in result}


def _ingest_prices(
    tickers: Iterable[str],
    *,
    start: date,
    interval: str,
    db_url: str | None,
    session_factory: sessionmaker[Session] | None,
    source: OHLCVSource,
) -> int:
    total = 0
    for ticker in tickers:
        raw_rows = list(source.fetch_daily(ticker, start=start, interval=interval))
        if not raw_rows:
            logger.warning("No OHLCV rows returned for %s", ticker)
            continue
        rows = _validate_candles(raw_rows, ticker)
        with _session_context(db_url, session_factory) as session:
            symbol_ids = ensure_symbols(
                session,
                [
                    {
                        "ticker": ticker,
                        "name": ticker,
                        "asset_class": "unknown",
                        "source": "yahoo",
                    }
                ],
            )
            total += upsert_candles(
                session,
                [
                    {
                        "symbol_id": symbol_ids[row.ticker],
                        "timestamp": row.timestamp.replace(tzinfo=None),
                        "interval": row.interval,
                        "open": row.open,
                        "high": row.high,
                        "low": row.low,
                        "close": row.close,
                        "adjusted_close": row.adjusted_close,
                        "volume": row.volume,
                        "quality_flag": "ok",
                        "source": row.source,
                    }
                    for row in rows
                ],
            )
    return total


def _validate_candles(rows: Iterable[OhlcvRow | Mapping[str, Any]], ticker: str) -> list[OhlcvRow]:
    validated: list[OhlcvRow] = []
    for row in rows:
        try:
            validated.append(row if isinstance(row, OhlcvRow) else OhlcvRow.model_validate(row))
        except ValidationError as exc:
            raise DataValidationError(f"Invalid OHLCV row for {ticker}: {exc}") from exc
    try:
        return OhlcvBatch(rows=validated).rows
    except ValidationError as exc:
        raise DataValidationError(f"Invalid OHLCV batch for {ticker}: {exc}") from exc


def _validate_fundamentals(
    rows: Iterable[FundamentalRow | Mapping[str, Any]],
    ticker: str,
) -> list[FundamentalRow]:
    validated: list[FundamentalRow] = []
    for row in rows:
        try:
            validated.append(row if isinstance(row, FundamentalRow) else FundamentalRow.model_validate(row))
        except ValidationError as exc:
            raise DataValidationError(f"Invalid fundamental row for {ticker}: {exc}") from exc
    return validated


def _validate_macro(rows: Iterable[MacroRow | Mapping[str, Any]], series_id: str) -> list[MacroRow]:
    validated: list[MacroRow] = []
    for row in rows:
        try:
            validated.append(row if isinstance(row, MacroRow) else MacroRow.model_validate(row))
        except ValidationError as exc:
            raise DataValidationError(f"Invalid macro row for {series_id}: {exc}") from exc
    return validated


@contextmanager
def _session_context(
    db_url: str | None,
    session_factory: sessionmaker[Session] | None,
) -> Iterator[Session]:
    if session_factory is not None:
        with session_factory.begin() as session:
            yield session
    else:
        with session_scope(db_url) as session:
            yield session
