from __future__ import annotations

from datetime import date, datetime

from qros.data.schemas import MacroObservation, OhlcvObservation, QualityFlag


def test_ohlcv_observation_flags_invalid_high_low_shape() -> None:
    observation = OhlcvObservation(
        ticker="AAPL",
        timestamp=datetime(2024, 1, 2),
        high=90.0,
        low=100.0,
    )

    assert observation.quality_flag == QualityFlag.invalid


def test_macro_observation_marks_missing_value() -> None:
    observation = MacroObservation(series_id="GDP", date=date(2024, 1, 1), value=None)

    assert observation.quality_flag == QualityFlag.nan
