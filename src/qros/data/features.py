"""Feature computation for warehouse OHLCV candles using pure Python math."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from qros.data.indicators import annualized_volatility, atr, rsi, sma, week52_extremes
from qros.data.ingestion import ensure_symbols
from qros.data.upsert import upsert_features
from qros.data.validation import FeatureRow
from qros.database.session import session_scope
from qros.warehouse.models import OhlcvCandle, Symbol


@dataclass(frozen=True)
class CandlePoint:
    """Small typed projection used for feature math."""

    date: date
    open: float
    high: float
    low: float
    close: float
    adjusted_close: float


def compute_features(
    tickers: Iterable[str] | None = None,
    *,
    db_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> int:
    """Compute technical features from warehouse candles."""

    total = 0
    with _session_context(db_url, session_factory) as session:
        target_tickers = list(tickers) if tickers is not None else _all_yahoo_tickers(session)
        symbol_ids = ensure_symbols(
            session,
            [
                {"ticker": ticker, "name": ticker, "asset_class": "unknown", "source": "yahoo"}
                for ticker in target_tickers
            ],
        )
        for ticker in target_tickers:
            history = _load_candles(session, symbol_ids[ticker])
            rows = _feature_rows_for_ticker(ticker, history)
            total += upsert_features(
                session,
                [
                    {
                        "symbol_id": symbol_ids[row.ticker],
                        "date": row.date,
                        "name": row.name,
                        "value": row.value,
                        "quality_flag": row.quality_flag.value,
                    }
                    for row in rows
                ],
            )
    return total


def _all_yahoo_tickers(session: Session) -> list[str]:
    return list(
        session.scalars(select(Symbol.ticker).where(Symbol.source == "yahoo").order_by(Symbol.ticker))
    )


def _load_candles(session: Session, symbol_id: int) -> list[CandlePoint]:
    rows = session.scalars(
        select(OhlcvCandle)
        .where(OhlcvCandle.symbol_id == symbol_id)
        .order_by(OhlcvCandle.timestamp)
    ).all()
    points: list[CandlePoint] = []
    for row in rows:
        if (
            row.open is None
            or row.high is None
            or row.low is None
            or row.close is None
            or row.adjusted_close is None
        ):
            continue
        points.append(
            CandlePoint(
                date=row.timestamp.date(),
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                adjusted_close=float(row.adjusted_close),
            )
        )
    return points


def _feature_rows_for_ticker(ticker: str, history: list[CandlePoint]) -> list[FeatureRow]:
    rows: list[FeatureRow] = []
    for end in range(1, len(history) + 1):
        window = history[:end]
        obs_date = window[-1].date
        highs = [point.high for point in window]
        lows = [point.low for point in window]
        closes = [point.adjusted_close for point in window]
        week52_high, week52_low = week52_extremes(highs, lows)
        values = {
            "rsi_14": rsi(closes, 14),
            "sma_20": sma(closes, 20),
            "sma_50": sma(closes, 50),
            "atr_14": atr(highs, lows, closes, 14),
            "volatility_20d": annualized_volatility(closes, 20),
            "week52_high": week52_high if len(window) >= 252 else None,
            "week52_low": week52_low if len(window) >= 252 else None,
        }
        for name, value in values.items():
            if value is None:
                continue
            rows.append(FeatureRow(ticker=ticker, date=obs_date, name=name, value=value))
    return rows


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
