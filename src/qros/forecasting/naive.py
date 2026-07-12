from __future__ import annotations

import numpy as np
import pandas as pd

from qros.forecasting.base import ForecastModel


class NaiveForecaster(ForecastModel):
    def __init__(self, method: str = "last_value", window: int = 20) -> None:
        if method not in {"last_value", "moving_average"}:
            raise ValueError("method must be 'last_value' or 'moving_average'")
        self.method = method
        self.window = window
        self.model_name = f"naive_{method}"
        self._series: pd.Series | None = None

    def fit(self, series: pd.Series) -> None:
        clean = series.astype("float64").dropna()
        if clean.empty:
            raise ValueError("Cannot fit NaiveForecaster on an empty series")
        self._series = clean

    def predict(self, horizon: int) -> pd.DataFrame:
        if self._series is None:
            raise RuntimeError("Call fit before predict")
        if horizon <= 0:
            raise ValueError("horizon must be positive")

        last_date = pd.Timestamp(self._series.index[-1])
        future_dates = pd.bdate_range(last_date + pd.offsets.BDay(1), periods=horizon)
        if self.method == "moving_average":
            predicted_value = float(self._series.tail(self.window).mean())
        else:
            predicted_value = float(self._series.iloc[-1])

        recent_std = float(self._series.pct_change().tail(63).std(skipna=True) or 0.0)
        steps = np.arange(1, horizon + 1)
        interval_width = predicted_value * recent_std * np.sqrt(steps)
        predictions = np.repeat(predicted_value, horizon)
        return pd.DataFrame(
            {
                "target_date": future_dates.date,
                "predicted_value": predictions,
                "lower_bound": predictions - interval_width,
                "upper_bound": predictions + interval_width,
                "model_name": self.model_name,
                "horizon": steps,
            }
        )
