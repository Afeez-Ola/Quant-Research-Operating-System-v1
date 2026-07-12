from __future__ import annotations

import logging
from datetime import date

import pandas as pd
import yfinance as yf
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from qros.database.models import Price
from qros.database.session import session_scope

logger = logging.getLogger(__name__)


def download_price_history(ticker: str, start: str, interval: str = "1d") -> pd.DataFrame:
    try:
        data = yf.download(
            ticker,
            start=start,
            interval=interval,
            auto_adjust=False,
            progress=False,
            threads=False,
        )
    except Exception as exc:
        logger.exception("Failed to download %s from Yahoo Finance: %s", ticker, exc)
        return pd.DataFrame()
    return normalize_yahoo_prices(data, ticker)


def download_many_tickers(
    tickers: list[str],
    start: str,
    interval: str = "1d",
) -> dict[str, pd.DataFrame]:
    results: dict[str, pd.DataFrame] = {}
    for ticker in tickers:
        frame = download_price_history(ticker, start=start, interval=interval)
        if frame.empty:
            logger.warning("No price data returned for %s", ticker)
        results[ticker] = frame
    return results


def normalize_yahoo_prices(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=[
                "ticker",
                "date",
                "open",
                "high",
                "low",
                "close",
                "adjusted_close",
                "volume",
                "source",
            ]
        )

    if isinstance(df.columns, pd.MultiIndex):
        df = df.droplevel([level for level in range(1, df.columns.nlevels)], axis=1)

    normalized = df.rename(
        columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj Close": "adjusted_close",
            "Volume": "volume",
        }
    ).copy()
    normalized = normalized.reset_index(names="date")
    normalized["date"] = pd.to_datetime(normalized["date"]).dt.date
    normalized["ticker"] = ticker
    normalized["source"] = "yahoo"
    normalized = normalized[
        ["ticker", "date", "open", "high", "low", "close", "adjusted_close", "volume", "source"]
    ]
    normalized = normalized.dropna(subset=["date", "adjusted_close"])
    return normalized.where(pd.notnull(normalized), None)


def save_prices_to_db(df: pd.DataFrame, db_url: str | None = None) -> int:
    if df.empty:
        return 0

    records = []
    for row in df.to_dict(orient="records"):
        records.append(
            {
                **row,
                "date": (
                    row["date"]
                    if isinstance(row["date"], date)
                    else pd.Timestamp(row["date"]).date()
                ),
            }
        )

    try:
        with session_scope(db_url) as session:
            statement = sqlite_insert(Price).values(records)
            statement = statement.on_conflict_do_update(
                index_elements=["ticker", "date", "source"],
                set_={
                    "open": statement.excluded.open,
                    "high": statement.excluded.high,
                    "low": statement.excluded.low,
                    "close": statement.excluded.close,
                    "adjusted_close": statement.excluded.adjusted_close,
                    "volume": statement.excluded.volume,
                },
            )
            session.execute(statement)
        return len(records)
    except SQLAlchemyError as exc:
        logger.exception("Failed to save prices: %s", exc)
        return 0
