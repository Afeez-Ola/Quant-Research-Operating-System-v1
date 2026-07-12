"""Live market-data sources behind lightweight protocols.

Imports for yfinance/pandas/requests live inside methods, so importing
``qros.data`` for offline tests does not load heavy network/data packages.
"""

from __future__ import annotations

import csv
import logging
import os
from collections.abc import Iterable
from datetime import date, datetime
from io import StringIO
from typing import Any, Protocol, cast

from pydantic import ValidationError

from qros.data.validation import FundamentalRow, MacroRow, OhlcvRow

logger = logging.getLogger(__name__)


class OHLCVSource(Protocol):
    """Source protocol for daily OHLCV rows."""

    def fetch_daily(
        self,
        ticker: str,
        *,
        start: date,
        end: date | None = None,
        interval: str = "1d",
    ) -> Iterable[OhlcvRow | dict[str, Any]]: ...


class FundamentalSource(Protocol):
    """Source protocol for company fundamental rows."""

    def fetch(self, ticker: str, *, as_of: date) -> Iterable[FundamentalRow | dict[str, Any]]: ...


class MacroSource(Protocol):
    """Source protocol for macro observations."""

    def fetch(
        self,
        fred_series_id: str,
        *,
        series_id: str,
        name: str,
        start: date | None = None,
    ) -> Iterable[MacroRow | dict[str, Any]]: ...


class YFinanceOHLCVSource:
    """Daily OHLCV from yfinance."""

    def fetch_daily(
        self,
        ticker: str,
        *,
        start: date,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[OhlcvRow]:
        import pandas as pd
        import yfinance as yf

        frame = yf.download(
            ticker,
            start=start.isoformat(),
            end=end.isoformat() if end else None,
            interval=interval,
            auto_adjust=False,
            progress=False,
        )
        if frame is None or frame.empty:
            return []
        if isinstance(frame.columns, pd.MultiIndex):
            if ticker in frame.columns.get_level_values(-1):
                frame = frame.xs(ticker, axis=1, level=-1)
            else:
                frame.columns = frame.columns.get_level_values(0)

        rows: list[OhlcvRow] = []
        for index, row in frame.iterrows():
            try:
                rows.append(
                    OhlcvRow.model_validate(
                        {
                            "ticker": ticker,
                            "timestamp": _to_datetime(index),
                            "open": row.get("Open"),
                            "high": row.get("High"),
                            "low": row.get("Low"),
                            "close": row.get("Close"),
                            "adjusted_close": row.get("Adj Close", row.get("Close")),
                            "volume": row.get("Volume"),
                            "interval": interval,
                            "source": "yahoo",
                        }
                    )
                )
            except ValidationError:
                continue
        return rows


class YFinanceFundamentalSource:
    """Fundamental metrics and next earnings date from yfinance."""

    def fetch(self, ticker: str, *, as_of: date) -> list[FundamentalRow]:
        import pandas as pd
        import yfinance as yf

        yahoo_ticker = yf.Ticker(ticker)
        info = yahoo_ticker.info or {}
        metrics = {
            "trailing_pe": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "dividend_yield": info.get("dividendYield"),
            "return_on_equity": info.get("returnOnEquity"),
            "eps_trailing": info.get("trailingEps"),
            "eps_forward": info.get("forwardEps"),
            "market_cap": info.get("marketCap"),
            "ebitda": info.get("ebitda"),
        }
        rows = [
            FundamentalRow(ticker=ticker, period_end=as_of, metric=metric, value=value)
            for metric, value in metrics.items()
            if value is not None and not pd.isna(value)
        ]
        earnings_date = _next_earnings_date(yahoo_ticker)
        if earnings_date is not None:
            rows.append(
                FundamentalRow(
                    ticker=ticker,
                    period_end=earnings_date,
                    metric="next_earnings_date",
                    value=None,
                )
            )
        return rows


class FredCsvMacroSource:
    """Macro data from FRED public graph CSV endpoints."""

    def fetch(
        self,
        fred_series_id: str,
        *,
        series_id: str,
        name: str,
        start: date | None = None,
    ) -> list[MacroRow]:
        import requests

        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fred_series_id}"
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        rows: list[MacroRow] = []
        reader = csv.DictReader(StringIO(response.text))
        for record in reader:
            obs_date = date.fromisoformat(record["observation_date"])
            if start is not None and obs_date < start:
                continue
            value = record.get(fred_series_id)
            if value is None or value.strip() in ("", "."):
                continue
            rows.append(
                MacroRow(
                    series_id=series_id,
                    name=name,
                    date=obs_date,
                    value=float(value),
                    source="fred",
                )
            )
        return rows


class FredApiMacroSource:
    """Macro data from the official FRED API using ``FRED_API_KEY``."""

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or os.getenv("FRED_API_KEY", "")

    def fetch(
        self,
        fred_series_id: str,
        *,
        series_id: str,
        name: str,
        start: date | None = None,
    ) -> list[MacroRow]:
        if not self._api_key:
            raise RuntimeError("FRED_API_KEY is not configured")
        import requests

        response = requests.get(
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "series_id": fred_series_id,
                "api_key": self._api_key,
                "file_type": "json",
                "observation_start": start.isoformat() if start else "1776-07-04",
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        rows: list[MacroRow] = []
        for observation in payload.get("observations", []):
            value = observation.get("value")
            if value is None or str(value).strip() in {"", "."}:
                continue
            rows.append(
                MacroRow(
                    series_id=series_id,
                    name=name,
                    date=date.fromisoformat(str(observation["date"])),
                    value=float(value),
                    source="fred",
                )
            )
        return rows


class AutoFredMacroSource:
    """Use official FRED API when keyed; otherwise fall back to public CSV."""

    def __init__(self) -> None:
        self._api_source = FredApiMacroSource()
        self._csv_source = FredCsvMacroSource()

    def fetch(
        self,
        fred_series_id: str,
        *,
        series_id: str,
        name: str,
        start: date | None = None,
    ) -> list[MacroRow]:
        if self._api_source._api_key:
            try:
                return self._api_source.fetch(
                    fred_series_id,
                    series_id=series_id,
                    name=name,
                    start=start,
                )
            except Exception:
                logger.exception("FRED API failed for %s; falling back to CSV", fred_series_id)
        return self._csv_source.fetch(fred_series_id, series_id=series_id, name=name, start=start)


class AlphaVantageQuoteSource:
    """Small Alpha Vantage quote helper for API-key smoke checks and dashboard cards."""

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or os.getenv("ALPHAVANTAGE_API_KEY", "")

    def fetch_quote(self, ticker: str) -> dict[str, float | str | None]:
        if not self._api_key:
            raise RuntimeError("ALPHAVANTAGE_API_KEY is not configured")
        import requests

        response = requests.get(
            "https://www.alphavantage.co/query",
            params={"function": "GLOBAL_QUOTE", "symbol": ticker, "apikey": self._api_key},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        if "Note" in payload:
            raise RuntimeError(str(payload["Note"]))
        if "Information" in payload:
            raise RuntimeError(str(payload["Information"]))
        quote = payload.get("Global Quote") or {}
        if not quote:
            raise RuntimeError(f"No Alpha Vantage quote returned for {ticker}")
        return {
            "ticker": quote.get("01. symbol") or ticker,
            "price": _float_or_none(quote.get("05. price")),
            "change": _float_or_none(quote.get("09. change")),
            "change_percent": _parse_percent(quote.get("10. change percent")),
            "volume": _float_or_none(quote.get("06. volume")),
            "latest_trading_day": quote.get("07. latest trading day"),
            "source": "alphavantage",
        }


def _next_earnings_date(yahoo_ticker: Any) -> date | None:
    import pandas as pd

    getter = getattr(yahoo_ticker, "get_earnings_dates", None)
    if getter is None:
        return None
    try:
        frame = getter(limit=12)
    except ImportError as exc:
        logger.info("Skipping earnings date fetch because optional parser is unavailable: %s", exc)
        return None
    except Exception as exc:
        logger.info("Skipping unavailable earnings dates: %s", exc)
        return None
    if frame is None or len(frame.index) == 0:
        return None
    dates = sorted(pd.Timestamp(value).date() for value in frame.index if pd.notna(value))
    today = date.today()
    future_dates = [value for value in dates if value >= today]
    if future_dates:
        return future_dates[0]
    return dates[-1] if dates else None


def _to_datetime(value: Any) -> datetime:
    if hasattr(value, "to_pydatetime"):
        return cast(datetime, value.to_pydatetime())
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    return datetime.fromisoformat(str(value))


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_percent(value: Any) -> float | None:
    if value is None:
        return None
    return _float_or_none(str(value).replace("%", "").strip())
