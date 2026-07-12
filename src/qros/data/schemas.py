from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class QualityFlag(StrEnum):
    ok = "ok"
    gap = "gap"
    nan = "nan"
    outlier = "outlier"
    invalid = "invalid"


class OhlcvObservation(BaseModel):
    ticker: str
    timestamp: datetime
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    adjusted_close: float | None = None
    volume: float | None = Field(default=None, ge=0)
    interval: str = "1d"
    source: str = "yahoo"
    quality_flag: QualityFlag = QualityFlag.ok

    @model_validator(mode="after")
    def validate_price_shape(self) -> OhlcvObservation:
        prices = [self.open, self.high, self.low, self.close, self.adjusted_close]
        if all(price is None for price in prices):
            self.quality_flag = QualityFlag.nan
            return self
        numeric_prices = [price for price in prices if price is not None]
        if any(price < 0 for price in numeric_prices):
            self.quality_flag = QualityFlag.invalid
            return self
        if self.high is not None and self.low is not None and self.high < self.low:
            self.quality_flag = QualityFlag.invalid
        return self


class MacroObservation(BaseModel):
    series_id: str
    date: date
    value: float | None = None
    source: str = "fred"
    quality_flag: QualityFlag = QualityFlag.ok

    @model_validator(mode="after")
    def mark_missing_value(self) -> MacroObservation:
        if self.value is None:
            self.quality_flag = QualityFlag.nan
        return self
