from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from qros.forecasting.base import ForecastModel

logger = logging.getLogger(__name__)


class TimesFMUnavailableError(RuntimeError):
    pass


class TimesFMForecaster(ForecastModel):
    """Lazy TimesFM adapter.

    QROS v1 forecasts adjusted close prices. TimesFM is zero-shot, but the common
    interface still uses fit() to store and validate the input context.
    """

    model_name = "timesfm"

    def __init__(self, context_length: int = 512, horizon: int = 30) -> None:
        self.context_length = context_length
        self.horizon = horizon
        self._series: pd.Series | None = None
        self._model: Any | None = None

    def fit(self, series: pd.Series) -> None:
        clean = series.astype("float64").dropna().tail(self.context_length)
        if clean.empty:
            raise ValueError("Cannot fit TimesFMForecaster on an empty series")
        self._series = clean

    def predict(self, horizon: int = 30) -> pd.DataFrame:
        if self._series is None:
            raise RuntimeError("Call fit before predict")
        model = self._load_model(horizon)
        context = [self._series.to_numpy(dtype=np.float32)]

        try:
            forecast, quantiles = model.forecast(context, freq=[0])
        except TypeError:
            forecast, quantiles = model.forecast(context)
        except Exception as exc:
            raise TimesFMUnavailableError(f"TimesFM inference failed: {exc}") from exc

        point_forecast = np.asarray(forecast[0], dtype=float)[:horizon]
        lower, upper = self._extract_bounds(quantiles, horizon, point_forecast)
        last_date = pd.Timestamp(self._series.index[-1])
        future_dates = pd.bdate_range(last_date + pd.offsets.BDay(1), periods=horizon)
        return pd.DataFrame(
            {
                "target_date": future_dates.date,
                "predicted_value": point_forecast,
                "lower_bound": lower,
                "upper_bound": upper,
                "model_name": self.model_name,
                "horizon": np.arange(1, horizon + 1),
            }
        )

    def _load_model(self, horizon: int) -> Any:
        if self._model is not None:
            return self._model
        try:
            import timesfm  # type: ignore[import-not-found]
        except Exception as exc:
            raise TimesFMUnavailableError(
                "TimesFM is not installed. Install with `pip install 'qros[timesfm]'` "
                "or run `qros forecast --model naive`."
            ) from exc

        try:
            params = timesfm.TimesFmHparams(
                backend="cpu",
                per_core_batch_size=32,
                horizon_len=horizon,
                context_len=self.context_length,
            )
            checkpoint = timesfm.TimesFmCheckpoint(
                huggingface_repo_id="google/timesfm-1.0-200m-pytorch"
            )
            self._model = timesfm.TimesFm(hparams=params, checkpoint=checkpoint)
        except Exception as exc:
            raise TimesFMUnavailableError(f"Could not initialize TimesFM: {exc}") from exc
        return self._model

    @staticmethod
    def _extract_bounds(
        quantiles: Any,
        horizon: int,
        point_forecast: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        try:
            quantile_array = np.asarray(quantiles[0], dtype=float)[:horizon]
            if quantile_array.ndim == 2 and quantile_array.shape[1] >= 3:
                return quantile_array[:, 0], quantile_array[:, -1]
        except Exception:
            logger.debug("TimesFM quantile output could not be parsed", exc_info=True)
        return point_forecast, point_forecast
