"""Warehouse-backed providers for the research agent."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import desc, select

from qros.agent.models import ResearchIdea, SymbolContext
from qros.data_ingestion.yahoo import download_price_history, save_prices_to_db
from qros.database.models import Forecast, Price
from qros.database.session import session_scope
from qros.warehouse.models import (
    Feature,
    Fundamental,
    MacroIndicator,
    OhlcvCandle,
    ResearchJournalEntry,
    Symbol,
)

logger = logging.getLogger(__name__)


class WarehouseContextProvider:
    """Assembles SymbolContext from DB data, with optional free Yahoo API fallback."""

    def __init__(
        self,
        *,
        db_url: str | None = None,
        fetch_if_missing: bool = True,
        live_start_date: str = "2018-01-01",
        live_interval: str = "1d",
    ) -> None:
        self._db_url = db_url
        self._fetch_if_missing = fetch_if_missing
        self._live_start_date = live_start_date
        self._live_interval = live_interval

    def get_context(self, symbol: str) -> SymbolContext:
        latest_price = self._latest_price(symbol)
        warehouse_candle = self._latest_warehouse_candle(symbol)
        if latest_price is None and warehouse_candle is None and self._fetch_if_missing:
            self._fetch_and_store_prices(symbol)
            latest_price = self._latest_price(symbol)
            warehouse_candle = self._latest_warehouse_candle(symbol)
        if latest_price is None and warehouse_candle is None:
            raise ValueError(f"No price history found for {symbol}")

        latest_forecast = self._latest_forecast(symbol)
        recent_prices = self._recent_prices(symbol)
        warehouse_prices = self._recent_warehouse_candles(symbol)
        fundamentals = self._latest_fundamentals(symbol)
        vix = self._latest_macro("VIX")
        ten_year_yield = self._latest_macro("US10Y")

        if warehouse_candle is not None:
            candle_price = warehouse_candle.adjusted_close or warehouse_candle.close
            assert candle_price is not None
            current_price = float(candle_price)
        else:
            assert latest_price is not None
            legacy_price = latest_price.adjusted_close or latest_price.close
            assert legacy_price is not None
            current_price = float(legacy_price)
        forecast_price = (
            float(latest_forecast.predicted_value) if latest_forecast is not None else current_price
        )
        lower_bound = getattr(latest_forecast, "lower_bound", None)
        upper_bound = getattr(latest_forecast, "upper_bound", None)
        forecast_std = _forecast_std(forecast_price, lower_bound, upper_bound)

        return SymbolContext(
            symbol=symbol,
            current_price=current_price,
            forecast_price=forecast_price,
            forecast_std=forecast_std,
            forecast_confidence=0.5 if latest_forecast is None else 0.65,
            week52_high=self._feature_value(symbol, "week52_high")
            or _safe_extreme(warehouse_prices or recent_prices, "high", max),
            week52_low=self._feature_value(symbol, "week52_low")
            or _safe_extreme(warehouse_prices or recent_prices, "low", min),
            earnings_date=fundamentals.get("next_earnings_date"),
            eps_estimate=fundamentals.get("eps_forward"),
            eps_prior=fundamentals.get("eps_trailing"),
            vix=vix,
            ten_year_yield=ten_year_yield,
        )

    def _latest_price(self, symbol: str) -> Price | None:
        with session_scope(self._db_url) as session:
            return session.scalar(
                select(Price)
                .where(Price.ticker == symbol)
                .order_by(desc(Price.date), desc(Price.id))
                .limit(1)
            )

    def _latest_forecast(self, symbol: str) -> Forecast | None:
        with session_scope(self._db_url) as session:
            return session.scalar(
                select(Forecast)
                .where(Forecast.ticker == symbol)
                .order_by(desc(Forecast.forecast_date), desc(Forecast.target_date), desc(Forecast.id))
                .limit(1)
            )

    def _recent_prices(self, symbol: str, limit: int = 252) -> list[Price]:
        with session_scope(self._db_url) as session:
            return list(
                session.scalars(
                    select(Price)
                    .where(Price.ticker == symbol)
                    .order_by(desc(Price.date), desc(Price.id))
                    .limit(limit)
                )
            )

    def _latest_warehouse_candle(self, symbol: str) -> OhlcvCandle | None:
        with session_scope(self._db_url) as session:
            return session.scalar(
                select(OhlcvCandle)
                .join(Symbol)
                .where(Symbol.ticker == symbol, Symbol.source == "yahoo")
                .order_by(desc(OhlcvCandle.timestamp), desc(OhlcvCandle.id))
                .limit(1)
            )

    def _recent_warehouse_candles(self, symbol: str, limit: int = 252) -> list[OhlcvCandle]:
        with session_scope(self._db_url) as session:
            return list(
                session.scalars(
                    select(OhlcvCandle)
                    .join(Symbol)
                    .where(Symbol.ticker == symbol, Symbol.source == "yahoo")
                    .order_by(desc(OhlcvCandle.timestamp), desc(OhlcvCandle.id))
                    .limit(limit)
                )
            )

    def _feature_value(self, symbol: str, name: str) -> float | None:
        with session_scope(self._db_url) as session:
            feature = session.scalar(
                select(Feature)
                .join(Symbol, Feature.symbol_id == Symbol.id)
                .where(Symbol.ticker == symbol, Symbol.source == "yahoo", Feature.name == name)
                .order_by(desc(Feature.date), desc(Feature.id))
                .limit(1)
            )
            return feature.value if feature is not None else None

    def _latest_macro(self, series_id: str) -> float | None:
        with session_scope(self._db_url) as session:
            row = session.scalar(
                select(MacroIndicator)
                .where(MacroIndicator.series_id == series_id, MacroIndicator.source == "fred")
                .order_by(desc(MacroIndicator.date), desc(MacroIndicator.id))
                .limit(1)
            )
            return row.value if row is not None else None

    def _latest_fundamentals(self, symbol: str) -> dict[str, Any]:
        with session_scope(self._db_url) as session:
            rows = list(
                session.scalars(
                    select(Fundamental)
                    .join(Symbol, Fundamental.symbol_id == Symbol.id)
                    .where(Symbol.ticker == symbol, Symbol.source == "yahoo")
                    .order_by(desc(Fundamental.period_end), desc(Fundamental.id))
                )
            )
        output: dict[str, Any] = {}
        for row in rows:
            if row.metric in output:
                continue
            if row.metric == "next_earnings_date":
                output[row.metric] = row.period_end
            elif row.value is not None:
                output[row.metric] = float(row.value)
        return output

    def _fetch_and_store_prices(self, symbol: str) -> int:
        logger.info("No local prices for %s; fetching free Yahoo Finance history", symbol)
        price_frame = download_price_history(
            symbol,
            start=self._live_start_date,
            interval=self._live_interval,
        )
        return save_prices_to_db(price_frame, db_url=self._db_url)


class WarehouseJournal:
    """Persists research ideas into the research_journal table."""

    def __init__(self, *, db_url: str | None = None) -> None:
        self._db_url = db_url

    def save(self, idea: ResearchIdea) -> int:
        metadata = {
            "entry_price": idea.entry_price,
            "target_price": idea.target_price,
            "stop_loss": idea.stop_loss,
            "reward_risk_ratio": idea.reward_risk_ratio,
            "created_by": "qros.agent",
            "created_on": date.today().isoformat(),
        }
        news = getattr(idea, "news", None)
        if news:
            metadata["news"] = [
                {
                    "title": item.title,
                    "url": item.url,
                    "source": item.source,
                    "published_at": (
                        item.published_at.isoformat() if item.published_at is not None else None
                    ),
                }
                for item in news
            ]
        with session_scope(self._db_url) as session:
            entry = ResearchJournalEntry(
                symbol=idea.symbol,
                action=idea.action.value,
                thesis=idea.thesis,
                rationale=idea.rationale,
                confidence=idea.confidence,
                anomaly_type=idea.anomaly_type.value,
                status="open",
                metadata_json=metadata,
                created_at=datetime.now(UTC).replace(tzinfo=None),
                updated_at=datetime.now(UTC).replace(tzinfo=None),
            )
            session.add(entry)
            session.flush()
            return int(entry.id)


def _forecast_std(
    forecast_price: float,
    lower_bound: float | None,
    upper_bound: float | None,
) -> float:
    if lower_bound is not None and upper_bound is not None:
        return max((float(upper_bound) - float(lower_bound)) / 4.0, 0.0)
    return max(abs(forecast_price) * 0.05, 0.01)


def _safe_extreme(prices: Sequence[Any], attr: str, reducer: Any) -> float | None:
    values = [float(value) for price in prices if (value := getattr(price, attr, None)) is not None]
    if not values:
        return None
    return float(reducer(values))
