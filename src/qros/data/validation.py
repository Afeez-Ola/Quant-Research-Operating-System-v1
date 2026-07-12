"""Strict validation models for warehouse ingestion."""

from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DataValidationError(ValueError):
    """Raised when source data is not safe to write to the warehouse."""


class QualityFlag(StrEnum):
    """Warehouse quality flags."""

    ok = "ok"
    gap = "gap"
    nan = "nan"
    outlier = "outlier"
    invalid = "invalid"


class OhlcvRow(BaseModel):
    """Validated daily OHLCV row."""

    model_config = ConfigDict(validate_assignment=True)

    ticker: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adjusted_close: Decimal
    volume: float = Field(ge=0)
    interval: str = "1d"
    source: str = "yahoo"

    @field_validator("open", "high", "low", "close", "adjusted_close", mode="before")
    @classmethod
    def parse_price(cls, value: Any) -> Decimal:
        price = _decimal(value)
        if price < 0:
            raise ValueError("prices must be non-negative")
        return price

    @field_validator("volume", mode="before")
    @classmethod
    def parse_volume(cls, value: Any) -> float:
        number = _finite_float(value)
        if number < 0:
            raise ValueError("volume must be non-negative")
        return number

    @model_validator(mode="after")
    def validate_ohlc_shape(self) -> OhlcvRow:
        if self.high < self.low:
            raise ValueError("high must be greater than or equal to low")
        if self.open > self.high or self.open < self.low:
            raise ValueError("open must sit within high/low range")
        if self.close > self.high or self.close < self.low:
            raise ValueError("close must sit within high/low range")
        if self.adjusted_close < 0:
            raise ValueError("adjusted_close must be non-negative")
        return self


class OhlcvBatch(BaseModel):
    """Validated ordered OHLCV batch."""

    rows: list[OhlcvRow]

    @model_validator(mode="after")
    def validate_batch_shape(self) -> OhlcvBatch:
        if not self.rows:
            raise ValueError("OHLCV batch is empty")
        timestamps = [row.timestamp for row in self.rows]
        if len(set(timestamps)) != len(timestamps):
            raise ValueError("OHLCV batch contains duplicate timestamps")
        if timestamps != sorted(timestamps):
            raise ValueError("OHLCV batch must be monotonic by timestamp")
        return self


class FundamentalRow(BaseModel):
    """Validated point-in-time fundamental metric."""

    ticker: str
    period_end: date
    metric: str
    value: Decimal | None = None
    source: str = "yahoo"

    @field_validator("value", mode="before")
    @classmethod
    def parse_optional_decimal(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        return _decimal(value)


class MacroRow(BaseModel):
    """Validated macro observation."""

    series_id: str
    name: str | None = None
    date: date
    value: float
    source: str = "fred"

    @field_validator("value", mode="before")
    @classmethod
    def parse_macro_value(cls, value: Any) -> float:
        return _finite_float(value)


class FeatureRow(BaseModel):
    """Validated computed feature metric."""

    ticker: str
    date: date
    name: str
    value: float
    quality_flag: QualityFlag = QualityFlag.ok

    @field_validator("value", mode="before")
    @classmethod
    def parse_feature_value(cls, value: Any) -> float:
        return _finite_float(value)


def _decimal(value: Any) -> Decimal:
    if value is None:
        raise ValueError("value is required")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("value must be finite")
    if _is_pandas_missing(value):
        raise ValueError("value must not be missing")
    try:
        decimal = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("value must be numeric") from exc
    if not decimal.is_finite():
        raise ValueError("value must be finite")
    return decimal


def _finite_float(value: Any) -> float:
    if value is None or _is_pandas_missing(value):
        raise ValueError("value is required")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("value must be finite")
    return number


def _is_pandas_missing(value: Any) -> bool:
    return value is None
