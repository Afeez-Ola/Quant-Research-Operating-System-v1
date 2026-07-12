from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select

from qros.database.session import session_scope
from qros.warehouse.models import MacroIndicator


@dataclass(frozen=True)
class MacroRiskRegime:
    name: str
    vix: float | None
    date: date | None
    exposure_multiplier: float
    forecast_band_multiplier: float
    recommendation_bias: int
    description: str


def classify_vix(vix: float | None, as_of: date | None = None) -> MacroRiskRegime:
    if vix is None:
        return MacroRiskRegime(
            name="Unknown",
            vix=None,
            date=as_of,
            exposure_multiplier=0.80,
            forecast_band_multiplier=1.15,
            recommendation_bias=-1,
            description="VIX is unavailable; use conservative sizing until macro data refreshes.",
        )
    if vix < 15:
        return MacroRiskRegime(
            name="Risk-on / calm",
            vix=vix,
            date=as_of,
            exposure_multiplier=1.00,
            forecast_band_multiplier=0.90,
            recommendation_bias=1,
            description="Low implied volatility; full exposure is acceptable if stock-specific signals agree.",
        )
    if vix < 25:
        return MacroRiskRegime(
            name="Neutral / normal",
            vix=vix,
            date=as_of,
            exposure_multiplier=0.85,
            forecast_band_multiplier=1.10,
            recommendation_bias=0,
            description="Moderate uncertainty; keep sizing disciplined and prefer higher-conviction setups.",
        )
    if vix < 35:
        return MacroRiskRegime(
            name="Risk-off / elevated",
            vix=vix,
            date=as_of,
            exposure_multiplier=0.65,
            forecast_band_multiplier=1.40,
            recommendation_bias=-1,
            description="Elevated implied volatility; reduce gross exposure and demand stronger upside.",
        )
    return MacroRiskRegime(
        name="Stress / crisis",
        vix=vix,
        date=as_of,
        exposure_multiplier=0.45,
        forecast_band_multiplier=1.80,
        recommendation_bias=-2,
        description="Market stress regime; prioritize capital preservation, liquidity, and smaller positions.",
    )


def latest_macro_regime(db_url: str | None = None) -> MacroRiskRegime:
    with session_scope(db_url) as session:
        row = session.scalars(
            select(MacroIndicator)
            .where(MacroIndicator.series_id == "VIX", MacroIndicator.value.is_not(None))
            .order_by(MacroIndicator.date.desc())
            .limit(1)
        ).first()
    if row is None:
        return classify_vix(None)
    return classify_vix(float(row.value), row.date)
