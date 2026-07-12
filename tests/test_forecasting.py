from __future__ import annotations

import numpy as np
import pandas as pd

from qros.forecasting.evaluation import directional_accuracy, mae, mape, rmse
from qros.forecasting.naive import NaiveForecaster
from qros.forecasting.sentiment_chart import SentimentChartForecaster
from qros.forecasting.service import run_forecast_for_ticker
from qros.news import NewsItem


class FakeNewsProvider:
    def get_news(self, symbol: str, company: str | None = None) -> list[NewsItem]:
        return [NewsItem(title=f"{symbol} beats estimates and raises guidance")]


def test_naive_forecast_output_shape() -> None:
    series = pd.Series(
        [100.0, 101.0, 102.0],
        index=pd.date_range("2024-01-01", periods=3, freq="B"),
    )
    model = NaiveForecaster()

    model.fit(series)
    forecast = model.predict(5)

    assert len(forecast) == 5
    assert set(
        ["target_date", "predicted_value", "lower_bound", "upper_bound", "model_name", "horizon"]
    ).issubset(forecast.columns)
    assert forecast["predicted_value"].tolist() == [102.0] * 5


def test_sentiment_chart_forecast_produces_non_flat_private_prediction() -> None:
    series = pd.Series(
        np.linspace(100.0, 120.0, 80),
        index=pd.date_range("2024-01-01", periods=80, freq="B"),
    )
    model = SentimentChartForecaster("AAPL", news_provider=FakeNewsProvider())

    model.fit(series)
    forecast = model.predict(10)

    assert len(forecast) == 10
    assert forecast["model_name"].iloc[0] == "sentiment_chart_private"
    assert forecast["predicted_value"].iloc[-1] > float(series.iloc[-1])


def test_forecast_evaluation_metrics() -> None:
    y_true = np.array([10.0, 20.0, 30.0])
    y_pred = np.array([12.0, 18.0, 33.0])

    assert mae(y_true, y_pred) == 7 / 3
    assert rmse(y_true, y_pred) == np.sqrt(17 / 3)
    assert mape(y_true, y_pred) == (0.2 + 0.1 + 0.1) / 3 * 100


def test_directional_accuracy() -> None:
    actual = pd.Series([100.0, 102.0, 101.0, 105.0])
    predicted = pd.Series([99.0, 101.0, 103.0, 104.0])

    assert directional_accuracy(actual, predicted) == 2 / 3


def test_forecast_service_tries_free_download_when_local_prices_missing(monkeypatch) -> None:
    calls = {"downloaded": False, "saved": False}

    def fake_load_adjusted_close(ticker: str, db_url: str | None = None) -> pd.Series:
        if calls["saved"]:
            return pd.Series(
                [100.0, 101.0, 102.0],
                index=pd.date_range("2024-01-01", periods=3, freq="B"),
                name=ticker,
            )
        return pd.Series(dtype="float64", name=ticker)

    def fake_download_price_history(ticker: str, start: str, interval: str = "1d") -> pd.DataFrame:
        calls["downloaded"] = True
        return pd.DataFrame({"ticker": [ticker], "adjusted_close": [100.0]})

    def fake_save_prices_to_db(df: pd.DataFrame, db_url: str | None = None) -> int:
        calls["saved"] = True
        return len(df)

    monkeypatch.setattr("qros.forecasting.service.load_adjusted_close", fake_load_adjusted_close)
    monkeypatch.setattr(
        "qros.forecasting.service.download_price_history",
        fake_download_price_history,
    )
    monkeypatch.setattr("qros.forecasting.service.save_prices_to_db", fake_save_prices_to_db)
    monkeypatch.setattr(
        "qros.forecasting.service._save_forecast",
        lambda forecast, db_url=None: None,
    )

    forecast = run_forecast_for_ticker("JPM", model_name="naive", horizon=2)

    assert calls == {"downloaded": True, "saved": True}
    assert len(forecast) == 2
    assert forecast["ticker"].tolist() == ["JPM", "JPM"]
