from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from qros.broker.factory import _load_dotenv_once
from qros.config import flatten_assets, load_settings
from qros.data.sources import AlphaVantageQuoteSource
from qros.data_ingestion.loaders import load_adjusted_close
from qros.data_ingestion.yahoo import download_price_history, save_prices_to_db
from qros.database.models import Forecast
from qros.database.session import session_scope
from qros.forecasting.base import ForecastModel
from qros.forecasting.naive import NaiveForecaster
from qros.forecasting.sentiment_chart import SentimentChartForecaster
from qros.forecasting.timesfm_model import TimesFMForecaster, TimesFMUnavailableError
from qros.macro.regime import latest_macro_regime

logger = logging.getLogger(__name__)


def get_forecaster(model_name: str, horizon: int, ticker: str = "") -> ForecastModel:
    if model_name == "timesfm":
        return TimesFMForecaster(
            context_length=load_settings().forecasting.context_length, horizon=horizon
        )
    if model_name in {"naive", "naive_last_value"}:
        return NaiveForecaster(method="last_value")
    if model_name == "naive_moving_average":
        return NaiveForecaster(method="moving_average")
    if model_name in {"sentiment_chart", "private_sentiment_chart"}:
        return SentimentChartForecaster(ticker=ticker)
    raise ValueError(f"Unsupported model: {model_name}")


def run_forecast_for_ticker(
    ticker: str,
    model_name: str = "timesfm",
    horizon: int = 30,
    db_url: str | None = None,
) -> pd.DataFrame:
    series = load_adjusted_close(ticker, db_url)
    if series.empty:
        logger.info("No local prices for %s. Trying free Yahoo Finance download.", ticker)
        settings = load_settings()
        prices = download_price_history(
            ticker,
            start=settings.market_data.start_date,
            interval=settings.market_data.interval,
        )
        save_prices_to_db(prices, db_url)
        series = load_adjusted_close(ticker, db_url)
    if series.empty:
        raise ValueError(
            f"No adjusted close prices found for {ticker}. Check the ticker or run ingestion first."
        )
    series = _append_alpha_quote_if_stale(series, ticker)

    forecaster = get_forecaster(model_name, horizon, ticker)
    try:
        forecaster.fit(series)
        forecast = forecaster.predict(horizon)
    except TimesFMUnavailableError:
        logger.warning("TimesFM unavailable. Falling back to NaiveForecaster.")
        forecaster = NaiveForecaster(method="last_value")
        forecaster.fit(series)
        forecast = forecaster.predict(horizon)

    forecast = _apply_macro_confidence(forecast, db_url)
    forecast["ticker"] = ticker
    forecast["forecast_date"] = pd.Timestamp(series.index[-1]).date()
    _save_forecast(forecast, db_url)
    return forecast


def run_forecasts_for_all_assets(
    model_name: str = "timesfm",
    horizon: int = 30,
    db_url: str | None = None,
) -> dict[str, pd.DataFrame]:
    results: dict[str, pd.DataFrame] = {}
    for ticker, _asset_class in flatten_assets():
        try:
            results[ticker] = run_forecast_for_ticker(ticker, model_name, horizon, db_url)
        except Exception as exc:
            logger.exception("Forecast failed for %s: %s", ticker, exc)
    return results


def _save_forecast(forecast: pd.DataFrame, db_url: str | None = None) -> None:
    records = []
    for row in forecast.to_dict(orient="records"):
        records.append(
            {
                "ticker": row["ticker"],
                "forecast_date": _as_date(row["forecast_date"]),
                "target_date": _as_date(row["target_date"]),
                "horizon": int(row["horizon"]),
                "model_name": row["model_name"],
                "predicted_value": float(row["predicted_value"]),
                "lower_bound": float(row["lower_bound"]) if pd.notna(row["lower_bound"]) else None,
                "upper_bound": float(row["upper_bound"]) if pd.notna(row["upper_bound"]) else None,
            }
        )
    with session_scope(db_url) as session:
        statement = sqlite_insert(Forecast).values(records)
        statement = statement.on_conflict_do_update(
            index_elements=["ticker", "forecast_date", "target_date", "model_name"],
            set_={
                "horizon": statement.excluded.horizon,
                "predicted_value": statement.excluded.predicted_value,
                "lower_bound": statement.excluded.lower_bound,
                "upper_bound": statement.excluded.upper_bound,
            },
        )
        session.execute(statement)


def _as_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return pd.Timestamp(value).date()


def _append_alpha_quote_if_stale(series: pd.Series, ticker: str) -> pd.Series:
    if series.empty:
        return series
    latest_date = pd.Timestamp(series.index[-1]).date()
    if latest_date >= date.today() - timedelta(days=2):
        return series
    try:
        _load_dotenv_once()
        quote = AlphaVantageQuoteSource().fetch_quote(ticker)
        price = quote.get("price")
        quote_date = quote.get("latest_trading_day")
        if price is None or not isinstance(quote_date, str):
            return series
        timestamp = pd.Timestamp(quote_date)
        if timestamp.date() <= latest_date:
            return series
        updated = series.copy()
        updated.loc[timestamp] = float(price)
        return updated.sort_index()
    except Exception:
        logger.info("Alpha Vantage stale-price fallback unavailable for %s", ticker)
        return series


def _apply_macro_confidence(forecast: pd.DataFrame, db_url: str | None) -> pd.DataFrame:
    regime = latest_macro_regime(db_url)
    if regime.forecast_band_multiplier == 1:
        return forecast
    adjusted = forecast.copy()
    midpoint = adjusted["predicted_value"].astype(float)
    lower_width = midpoint - adjusted["lower_bound"].astype(float)
    upper_width = adjusted["upper_bound"].astype(float) - midpoint
    adjusted["lower_bound"] = (midpoint - lower_width * regime.forecast_band_multiplier).clip(
        lower=0
    )
    adjusted["upper_bound"] = midpoint + upper_width * regime.forecast_band_multiplier
    return adjusted
