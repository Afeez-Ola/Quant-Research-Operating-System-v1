from __future__ import annotations

import os
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import func

from qros.broker.factory import _load_dotenv_once
from qros.config import flatten_assets, load_settings
from qros.data.sources import AlphaVantageQuoteSource, AutoFredMacroSource
from qros.data_ingestion.loaders import load_adjusted_close, load_adjusted_close_frame
from qros.data_ingestion.yahoo import download_price_history, save_prices_to_db
from qros.database.models import (
    Forecast,
    Price,
    ResearchItem,
    ResearchUpdateLog,
    VolatilitySeries,
)
from qros.database.session import session_scope
from qros.macro.regime import MacroRiskRegime, classify_vix, latest_macro_regime
from qros.news import NewsItem, YahooFinanceNewsProvider


def normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def configured_tickers() -> list[str]:
    return [ticker for ticker, _asset_class in flatten_assets()]


def database_tickers() -> list[str]:
    with session_scope() as session:
        rows = session.query(Price.ticker).distinct().order_by(Price.ticker).all()
    return [row.ticker for row in rows]


def available_tickers() -> list[str]:
    return sorted(set(configured_tickers()) | set(database_tickers()))


def latest_prices() -> pd.DataFrame:
    rows = []
    with session_scope() as session:
        for ticker in available_tickers():
            price_rows = (
                session.query(Price)
                .filter(Price.ticker == ticker)
                .order_by(Price.date.desc())
                .limit(2)
                .all()
            )
            if not price_rows:
                continue
            latest = price_rows[0]
            previous = price_rows[1] if len(price_rows) > 1 else None
            daily_return = None
            if previous and latest.adjusted_close and previous.adjusted_close:
                daily_return = latest.adjusted_close / previous.adjusted_close - 1
            rows.append(
                {
                    "ticker": ticker,
                    "date": latest.date,
                    "adjusted_close": latest.adjusted_close,
                    "daily_return": daily_return,
                    "volume": latest.volume,
                }
            )
    return pd.DataFrame(rows)


def fetch_free_price_history(ticker: str) -> int:
    settings = load_settings()
    frame = download_price_history(
        normalize_ticker(ticker),
        start=settings.market_data.start_date,
        interval=settings.market_data.interval,
    )
    return save_prices_to_db(frame)


def forecasts(ticker: str) -> pd.DataFrame:
    normalized = normalize_ticker(ticker)
    with session_scope() as session:
        rows = (
            session.query(Forecast)
            .filter(Forecast.ticker == normalized)
            .order_by(Forecast.forecast_date.desc(), Forecast.horizon)
            .all()
        )
    return pd.DataFrame(
        [
            {
                "forecast_date": row.forecast_date,
                "target_date": row.target_date,
                "horizon": row.horizon,
                "model_name": row.model_name,
                "predicted_value": row.predicted_value,
                "lower_bound": row.lower_bound,
                "upper_bound": row.upper_bound,
                "actual_value": row.actual_value,
            }
            for row in rows
        ]
    )


def volatility(ticker: str) -> pd.DataFrame:
    normalized = normalize_ticker(ticker)
    with session_scope() as session:
        rows = (
            session.query(VolatilitySeries)
            .filter(VolatilitySeries.ticker == normalized)
            .order_by(VolatilitySeries.date)
            .all()
        )
    return pd.DataFrame(
        [
            {
                "date": row.date,
                "rolling_vol_21": row.rolling_vol_21,
                "rolling_vol_63": row.rolling_vol_63,
                "rolling_vol_252": row.rolling_vol_252,
            }
            for row in rows
        ]
    )


def price_history_frame(ticker: str) -> pd.DataFrame:
    series = load_adjusted_close(normalize_ticker(ticker))
    if series.empty:
        return pd.DataFrame(columns=["date", "adjusted_close", "return"])
    frame = series.rename("adjusted_close").reset_index().rename(columns={"index": "date"})
    frame["return"] = frame["adjusted_close"].pct_change()
    return frame


def quote_freshness(ticker: str, max_age_days: int = 2) -> dict[str, object]:
    """Compare local/Yahoo history freshness with Alpha Vantage when stale."""

    normalized = normalize_ticker(ticker)
    history = price_history_frame(normalized)
    local_date: date | None = None
    if not history.empty:
        local_date = pd.Timestamp(history["date"].iloc[-1]).date()
    is_stale = local_date is None or local_date < date.today() - timedelta(days=max_age_days)
    result: dict[str, object] = {
        "source": "local/yahoo",
        "local_date": local_date.isoformat() if local_date else None,
        "quote_date": local_date.isoformat() if local_date else None,
        "price": float(history["adjusted_close"].iloc[-1]) if not history.empty else None,
        "is_stale": is_stale,
        "used_alpha_vantage": False,
        "status": "fresh" if not is_stale else "stale",
    }
    if not is_stale:
        return result
    try:
        _load_dotenv_once()
        quote = AlphaVantageQuoteSource().fetch_quote(normalized)
        if quote.get("price") is not None:
            result.update(
                {
                    "source": "alphavantage",
                    "quote_date": quote.get("latest_trading_day"),
                    "price": quote.get("price"),
                    "used_alpha_vantage": True,
                    "status": "alpha_vantage_fallback",
                }
            )
    except Exception as exc:
        result["status"] = f"stale_alpha_unavailable: {exc}"
    return result


def latest_update_timestamp() -> datetime | None:
    with session_scope() as session:
        price_date = session.query(func.max(Price.date)).scalar()
        research_date = session.query(func.max(ResearchUpdateLog.created_at)).scalar()
    candidates = [
        pd.Timestamp(value).to_pydatetime() for value in [price_date, research_date] if value
    ]
    return max(candidates) if candidates else None


def database_counts() -> dict[str, int]:
    with session_scope() as session:
        return {
            "assets": len(available_tickers()),
            "price_rows": session.query(Price).count(),
            "forecasts": session.query(Forecast).count(),
            "research_items": session.query(ResearchItem).count(),
        }


def tracked_price_matrix(tickers: list[str] | None = None) -> pd.DataFrame:
    selected = tickers or available_tickers()
    if not selected:
        return pd.DataFrame()
    return load_adjusted_close_frame(selected)


def latest_market_news(ticker: str, limit: int = 8) -> list[NewsItem]:
    provider = YahooFinanceNewsProvider(max_items=limit)
    return provider.get_news(normalize_ticker(ticker))


def ticker_quick_info(ticker: str) -> dict[str, object]:
    """Compact summary for a ticker info panel: price, return, vol, forecast, top headline."""
    normalized = normalize_ticker(ticker)
    history = price_history_frame(normalized)
    last_price = daily_return = vol_21 = next_forecast = top_headline = None
    if not history.empty:
        last_price = float(history["adjusted_close"].iloc[-1])
        if len(history) >= 2:
            prev = float(history["adjusted_close"].iloc[-2])
            daily_return = last_price / prev - 1 if prev else None
    vol_frame = volatility(normalized)
    if not vol_frame.empty:
        row = vol_frame.dropna(subset=["rolling_vol_21"]).tail(1)
        if not row.empty:
            vol_21 = float(row.iloc[0]["rolling_vol_21"])
    fc_frame = forecasts(normalized)
    if not fc_frame.empty:
        next_forecast = float(fc_frame.sort_values("horizon").iloc[0]["predicted_value"])
    try:
        news = latest_market_news(normalized, limit=2)
        top_headline = news[0].title if news else None
    except Exception:
        pass
    return {
        "ticker": normalized,
        "last_price": last_price,
        "daily_return": daily_return,
        "vol_21": vol_21,
        "next_forecast": next_forecast,
        "top_headline": top_headline,
    }


def macro_risk_regime() -> MacroRiskRegime:
    try:
        return latest_macro_regime()
    except Exception:
        return classify_vix(None)


def external_api_status(ticker: str) -> dict[str, object]:
    _load_dotenv_once()
    status: dict[str, object] = {
        "fred_key_configured": bool(os.getenv("FRED_API_KEY")),
        "alphavantage_key_configured": bool(os.getenv("ALPHAVANTAGE_API_KEY")),
        "fred_latest": None,
        "alphavantage_quote": None,
        "errors": [],
    }
    errors: list[str] = []
    try:
        fred_rows = AutoFredMacroSource().fetch(
            "VIXCLS",
            series_id="VIX",
            name="CBOE Volatility Index: VIX",
            start=None,
        )
        if fred_rows:
            latest = fred_rows[-1]
            status["fred_latest"] = {
                "series": latest.series_id,
                "date": latest.date.isoformat(),
                "value": latest.value,
            }
    except Exception as exc:
        errors.append(f"FRED: {exc}")
    try:
        status["alphavantage_quote"] = AlphaVantageQuoteSource().fetch_quote(normalize_ticker(ticker))
    except Exception as exc:
        errors.append(f"Alpha Vantage: {exc}")
    status["errors"] = errors
    return status
