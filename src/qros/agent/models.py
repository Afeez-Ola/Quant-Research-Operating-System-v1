"""Pydantic models for the QROS research agent."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from qros.news import NewsItem


class Action(StrEnum):
    """Direction of a proposed trade."""

    LONG = "long"
    SHORT = "short"
    HOLD = "hold"


class AnomalyType(StrEnum):
    """Category of the detected opportunity."""

    EARNINGS_MISS = "earnings_miss"
    EARNINGS_BEAT = "earnings_beat"
    PRICE_BREAKOUT = "price_breakout"
    MEAN_REVERSION = "mean_reversion"
    MACRO_CATALYST = "macro_catalyst"
    NONE = "none"


class SymbolContext(BaseModel):
    """Market context for one symbol, assembled from QROS data services."""

    symbol: str
    current_price: float
    forecast_price: float
    forecast_std: float
    forecast_confidence: float = Field(ge=0.0, le=1.0)
    week52_high: float | None = None
    week52_low: float | None = None
    earnings_date: date | None = None
    eps_estimate: float | None = None
    eps_prior: float | None = None
    sentiment_score: float | None = Field(default=None, ge=-1.0, le=1.0)
    news_summary: str | None = None
    news: list[NewsItem] = Field(default_factory=list)
    vix: float | None = None
    ten_year_yield: float | None = None

    @property
    def forecast_deviation_pct(self) -> float:
        """Percent gap between forecast and current price."""
        if self.current_price == 0:
            return 0.0
        return (self.forecast_price - self.current_price) / self.current_price * 100.0


class AnomalyScan(BaseModel):
    """Cheap first-pass result from the watchlist scanner."""

    symbol: str
    is_anomaly: bool
    anomaly_type: AnomalyType
    confidence: float = Field(ge=0.0, le=1.0)
    catalyst: str
    rationale: str


class ResearchIdea(BaseModel):
    """Full research output produced for symbols that pass the scan."""

    symbol: str
    action: Action
    anomaly_type: AnomalyType
    thesis: str
    entry_price: float
    target_price: float
    stop_loss: float
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str

    @property
    def reward_risk_ratio(self) -> float:
        """Reward-to-risk based on entry, target, and stop."""
        reward = abs(self.target_price - self.entry_price)
        risk = abs(self.entry_price - self.stop_loss)
        if risk == 0:
            return 0.0
        return reward / risk
