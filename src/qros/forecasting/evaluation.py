from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from qros.database.models import Forecast, ForecastEvaluation, Price
from qros.database.session import session_scope


def mae(y_true: pd.Series | np.ndarray, y_pred: pd.Series | np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred))))


def rmse(y_true: pd.Series | np.ndarray, y_pred: pd.Series | np.ndarray) -> float:
    return float(math.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def mape(y_true: pd.Series | np.ndarray, y_pred: pd.Series | np.ndarray) -> float:
    actual = np.asarray(y_true, dtype=float)
    predicted = np.asarray(y_pred, dtype=float)
    mask = actual != 0
    if not np.any(mask):
        return float("nan")
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def directional_accuracy(actual_series: pd.Series, predicted_series: pd.Series) -> float:
    aligned = pd.concat([actual_series, predicted_series], axis=1).dropna()
    if len(aligned) < 2:
        return float("nan")
    actual_direction = np.sign(aligned.iloc[:, 0].diff().dropna())
    predicted_direction = np.sign(aligned.iloc[:, 1].diff().dropna())
    return float((actual_direction == predicted_direction).mean())


def evaluate_forecast_for_ticker(
    ticker: str,
    model_name: str,
    db_url: str | None = None,
) -> dict[str, float | str | date | int]:
    with session_scope(db_url) as session:
        forecast_rows = (
            session.query(Forecast)
            .filter(Forecast.ticker == ticker, Forecast.model_name.like(f"{model_name}%"))
            .order_by(Forecast.target_date)
            .all()
        )
        price_map = {
            row.date: row.adjusted_close
            for row in session.query(Price.date, Price.adjusted_close)
            .filter(Price.ticker == ticker, Price.adjusted_close.isnot(None))
            .all()
        }

        actual_values: list[float] = []
        predicted_values: list[float] = []
        target_dates: list[date] = []
        for forecast in forecast_rows:
            actual = price_map.get(forecast.target_date)
            if actual is None:
                continue
            forecast.actual_value = actual
            actual_values.append(float(actual))
            predicted_values.append(float(forecast.predicted_value))
            target_dates.append(forecast.target_date)

        if not actual_values:
            return {
                "ticker": ticker,
                "model_name": model_name,
                "observations": 0,
                "mae": float("nan"),
                "rmse": float("nan"),
                "mape": float("nan"),
                "directional_accuracy": float("nan"),
            }

        actual_series = pd.Series(actual_values, index=pd.to_datetime(target_dates))
        predicted_series = pd.Series(predicted_values, index=pd.to_datetime(target_dates))
        metrics = {
            "ticker": ticker,
            "model_name": model_name,
            "observations": len(actual_values),
            "evaluation_start": min(target_dates),
            "evaluation_end": max(target_dates),
            "mae": mae(actual_series, predicted_series),
            "rmse": rmse(actual_series, predicted_series),
            "mape": mape(actual_series, predicted_series),
            "directional_accuracy": directional_accuracy(actual_series, predicted_series),
        }
        session.add(
            ForecastEvaluation(
                ticker=ticker,
                model_name=model_name,
                evaluation_start=metrics["evaluation_start"],
                evaluation_end=metrics["evaluation_end"],
                mae=metrics["mae"],
                rmse=metrics["rmse"],
                mape=metrics["mape"],
                directional_accuracy=metrics["directional_accuracy"],
            )
        )
    return metrics
