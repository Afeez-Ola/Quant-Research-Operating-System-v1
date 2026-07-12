from __future__ import annotations

from datetime import date
from importlib.resources import files
from pathlib import Path

import pandas as pd
from sqlalchemy import func

from qros.config import PROJECT_ROOT, flatten_assets
from qros.database.models import Forecast, Price, VolatilitySeries
from qros.database.session import session_scope
from qros.portfolio.optimization import equal_weight_portfolio


def generate_daily_report(
    report_date: date | None = None,
    output_dir: str | Path = "data/reports",
    db_url: str | None = None,
) -> Path:
    current_date = report_date or date.today()
    output_path = PROJECT_ROOT / output_dir
    output_path.mkdir(parents=True, exist_ok=True)
    report_path = output_path / f"daily_report_{current_date.isoformat()}.md"

    sections = _build_sections(db_url)
    template = files("qros.research.templates").joinpath("daily_report.md").read_text()
    report_path.write_text(
        template.format(report_date=current_date.isoformat(), **sections), encoding="utf-8"
    )
    return report_path


def _build_sections(db_url: str | None = None) -> dict[str, str]:
    with session_scope(db_url) as session:
        latest_dates = dict(
            session.query(Price.ticker, func.max(Price.date)).group_by(Price.ticker).all()
        )
        price_rows = (
            session.query(Price)
            .filter(Price.date.in_(list(latest_dates.values())))
            .order_by(Price.ticker, Price.date.desc())
            .all()
        )
        forecast_rows = (
            session.query(Forecast)
            .order_by(Forecast.forecast_date.desc(), Forecast.ticker, Forecast.horizon)
            .limit(100)
            .all()
        )
        volatility_rows = (
            session.query(VolatilitySeries)
            .order_by(VolatilitySeries.date.desc(), VolatilitySeries.ticker)
            .limit(100)
            .all()
        )

    if not price_rows:
        market_summary = "No market data is available. Run `qros ingest-prices` first."
        best = worst = "Data is missing."
    else:
        prices = pd.DataFrame(
            [
                {
                    "ticker": row.ticker,
                    "date": row.date,
                    "close": row.adjusted_close,
                    "daily_return": _latest_daily_return(row.ticker, db_url),
                }
                for row in price_rows
            ]
        ).drop_duplicates("ticker")
        market_summary = f"Latest database snapshot covers {len(prices)} assets."
        ranked = prices.dropna(subset=["daily_return"]).sort_values("daily_return", ascending=False)
        best = _format_ranked(ranked.head(5))
        worst = _format_ranked(ranked.tail(5).sort_values("daily_return"))

    volatility_watch = _format_volatility(volatility_rows)
    forecast_summary = _format_forecasts(forecast_rows)
    tickers = [ticker for ticker, _asset_class in flatten_assets()]
    portfolio = equal_weight_portfolio(tickers).head(10)
    portfolio_suggestion = "\n".join(
        f"- {ticker}: {weight:.2%}" for ticker, weight in portfolio.items()
    )
    risk_notes = (
        "Forecasts are experimental and should be evaluated before use. "
        "Financial markets are noisy, non-stationary, and regime-dependent."
    )
    study_note = "Compare naive forecasts against TimesFM before trusting any model uplift."
    return {
        "market_summary": market_summary,
        "best_performers": best,
        "worst_performers": worst,
        "volatility_watch": volatility_watch,
        "forecast_summary": forecast_summary,
        "portfolio_suggestion": portfolio_suggestion,
        "risk_notes": risk_notes,
        "study_note": study_note,
    }


def _latest_daily_return(ticker: str, db_url: str | None = None) -> float | None:
    with session_scope(db_url) as session:
        rows = (
            session.query(Price.adjusted_close)
            .filter(Price.ticker == ticker, Price.adjusted_close.isnot(None))
            .order_by(Price.date.desc())
            .limit(2)
            .all()
        )
    if len(rows) < 2 or rows[1][0] in {None, 0}:
        return None
    return float(rows[0][0] / rows[1][0] - 1)


def _format_ranked(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "Data is missing."
    return "\n".join(
        f"- {row.ticker}: {row.daily_return:.2%}" for row in frame.itertuples(index=False)
    )


def _format_volatility(rows: list[VolatilitySeries]) -> str:
    if not rows:
        return "Volatility data is missing. Run `qros compute-features` first."
    seen: set[str] = set()
    lines = []
    for row in rows:
        if row.ticker in seen or row.rolling_vol_21 is None:
            continue
        seen.add(row.ticker)
        lines.append(f"- {row.ticker}: 21-day annualized volatility {row.rolling_vol_21:.2%}")
        if len(lines) == 5:
            break
    return "\n".join(lines) if lines else "Volatility data is missing."


def _format_forecasts(rows: list[Forecast]) -> str:
    if not rows:
        return "Forecast data is missing. Run `qros forecast --model naive` first."
    lines = []
    seen: set[str] = set()
    for row in rows:
        key = f"{row.ticker}-{row.model_name}"
        if key in seen:
            continue
        seen.add(key)
        lines.append(
            f"- {row.ticker} ({row.model_name}): horizon {row.horizon}, "
            f"predicted adjusted close {row.predicted_value:.2f}"
        )
        if len(lines) == 8:
            break
    return "\n".join(lines)
