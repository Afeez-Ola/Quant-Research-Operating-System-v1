from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from qros.data.features import compute_features
from qros.data.indicators import annualized_volatility, atr, rsi, sma, week52_extremes
from qros.data.ingestion import backfill_prices, update_fundamentals, update_macro
from qros.data.validation import DataValidationError, OhlcvBatch, OhlcvRow
from qros.warehouse.models import Base, Feature, Fundamental, MacroIndicator, OhlcvCandle, Symbol


@pytest.fixture
def sf() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def candle_payload(day: int, close: float, **overrides: Any) -> dict[str, Any]:
    timestamp = datetime(2024, 1, 1) + timedelta(days=day - 1)
    payload: dict[str, Any] = {
        "ticker": "AAPL",
        "timestamp": timestamp,
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "adjusted_close": close,
        "volume": 1_000_000,
        "interval": "1d",
        "source": "yahoo",
    }
    payload.update(overrides)
    return payload


class FakeOHLCVSource:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    def fetch_daily(
        self,
        ticker: str,
        *,
        start: date,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[dict[str, Any]]:
        return [{**row, "ticker": ticker, "interval": interval} for row in self.rows]


class FakeFundamentalSource:
    def fetch(self, ticker: str, *, as_of: date) -> list[dict[str, Any]]:
        return [
            {"ticker": ticker, "period_end": as_of, "metric": "trailing_pe", "value": 20.0},
            {"ticker": ticker, "period_end": as_of, "metric": "eps_forward", "value": 6.5},
            {"ticker": ticker, "period_end": as_of, "metric": "eps_trailing", "value": 5.5},
            {"ticker": ticker, "period_end": as_of, "metric": "return_on_equity", "value": 0.2},
            {
                "ticker": ticker,
                "period_end": date(2099, 1, 30),
                "metric": "next_earnings_date",
                "value": None,
            },
        ]


class FakeMacroSource:
    def fetch(
        self,
        fred_series_id: str,
        *,
        series_id: str,
        name: str,
        start: date | None = None,
    ) -> list[dict[str, Any]]:
        return [
            {"series_id": series_id, "name": name, "date": date(2024, 1, 2), "value": 10.0},
            {"series_id": series_id, "name": name, "date": date(2024, 1, 3), "value": 11.0},
        ]


def test_ohlcv_validation_rejects_nan_negative_and_non_monotonic() -> None:
    with pytest.raises(ValueError, match="prices must be non-negative"):
        OhlcvRow.model_validate(candle_payload(2, -1))

    with pytest.raises(ValueError, match="value must be finite"):
        OhlcvRow.model_validate(candle_payload(2, 100, open=float("nan")))

    row_one = OhlcvRow.model_validate(candle_payload(3, 101))
    row_two = row_one.model_copy(update={"timestamp": datetime(2024, 1, 2)})
    with pytest.raises(ValueError, match="monotonic"):
        OhlcvBatch(rows=[row_one, row_two])


def test_pure_indicators_are_exact_and_dependency_free() -> None:
    assert sma([1, 2, 3, 4], 2) == pytest.approx(3.5)
    assert rsi(list(range(1, 16))) == 100.0
    assert rsi(list(range(15, 0, -1))) == 0.0
    assert atr([11, 11, 11], [9, 9, 9], [10, 10, 10], 2) == pytest.approx(2.0)
    assert annualized_volatility([10.0] * 25, 20) == pytest.approx(0.0)
    assert week52_extremes([10, 12, 9], [8, 7, 6]) == (12, 6)


def test_price_backfill_persists_decimal_and_upserts_idempotently(sf: sessionmaker[Session]) -> None:
    first_source = FakeOHLCVSource([candle_payload(2, 101), candle_payload(3, 102)])
    second_source = FakeOHLCVSource([candle_payload(2, 101), candle_payload(3, 103.5, high=104.5)])

    inserted = backfill_prices(["AAPL"], start="2024-01-01", session_factory=sf, source=first_source)
    updated = backfill_prices(["AAPL"], start="2024-01-01", session_factory=sf, source=second_source)

    with sf() as session:
        symbol = session.scalar(select(Symbol).where(Symbol.ticker == "AAPL"))
        candles = list(session.scalars(select(OhlcvCandle).order_by(OhlcvCandle.timestamp)))

    assert inserted == 2
    assert updated == 2
    assert symbol is not None
    assert len(candles) == 2
    assert isinstance(candles[-1].close, Decimal)
    assert candles[-1].close == Decimal("103.500000")


def test_macro_upsert_uses_qros_series_names(sf: sessionmaker[Session]) -> None:
    count = update_macro(start="2024-01-01", session_factory=sf, source=FakeMacroSource())

    with sf() as session:
        rows = list(session.scalars(select(MacroIndicator).order_by(MacroIndicator.series_id)))

    assert count == 4
    assert {row.series_id for row in rows} == {"US10Y", "VIX"}
    assert {row.source for row in rows} == {"fred"}


def test_fundamental_upsert_stores_metrics_and_next_earnings(sf: sessionmaker[Session]) -> None:
    count = update_fundamentals(
        ["AAPL"],
        as_of=date(2024, 1, 3),
        session_factory=sf,
        source=FakeFundamentalSource(),
    )

    with sf() as session:
        rows = list(session.scalars(select(Fundamental).order_by(Fundamental.metric)))

    assert count == 5
    assert {row.metric for row in rows} >= {"trailing_pe", "eps_forward", "next_earnings_date"}
    earnings = [row for row in rows if row.metric == "next_earnings_date"][0]
    assert earnings.period_end == date(2099, 1, 30)
    assert earnings.value is None


def test_compute_features_writes_expected_metric_rows(sf: sessionmaker[Session]) -> None:
    rows = [
        candle_payload(index + 1, 100.0 + index, timestamp=datetime(2024, 1, 1) + timedelta(days=index))
        for index in range(260)
    ]
    backfill_prices(["AAPL"], start="2024-01-01", session_factory=sf, source=FakeOHLCVSource(rows))
    count = compute_features(["AAPL"], session_factory=sf)

    with sf() as session:
        feature_rows = list(session.scalars(select(Feature).order_by(Feature.name, Feature.date)))

    assert count > 0
    assert {row.name for row in feature_rows} == {
        "atr_14",
        "rsi_14",
        "sma_20",
        "sma_50",
        "volatility_20d",
        "week52_high",
        "week52_low",
    }
    assert all(row.value is not None for row in feature_rows)


def test_invalid_source_rows_are_rejected_before_write(sf: sessionmaker[Session]) -> None:
    source = FakeOHLCVSource([candle_payload(2, 100, open=float("nan"))])

    with pytest.raises(DataValidationError):
        backfill_prices(["AAPL"], start="2024-01-01", session_factory=sf, source=source)

    with sf() as session:
        assert session.scalar(select(OhlcvCandle)) is None
