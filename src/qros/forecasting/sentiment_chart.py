from __future__ import annotations

import math

import numpy as np
import pandas as pd

from qros.forecasting.base import ForecastModel
from qros.news import NewsItem, NewsProvider, YahooFinanceNewsProvider


class SentimentChartForecaster(ForecastModel):
    """Private local forecaster using chart signals and free news sentiment.

    The model does not call an LLM. It combines recent price trend, RSI-style
    overbought/oversold pressure, realized volatility, and a lightweight news
    sentiment score from sourced headlines.
    """

    def __init__(
        self,
        ticker: str,
        *,
        news_provider: NewsProvider | None = None,
        max_daily_drift: float = 0.006,
    ) -> None:
        self.ticker = ticker
        self.news_provider = news_provider or YahooFinanceNewsProvider(max_items=8)
        self.max_daily_drift = max_daily_drift
        self.model_name = "sentiment_chart_private"
        self._series: pd.Series | None = None
        self._sentiment_score = 0.0

    def fit(self, series: pd.Series) -> None:
        clean = series.astype("float64").replace([np.inf, -np.inf], np.nan).dropna()
        if clean.empty:
            raise ValueError("Cannot fit SentimentChartForecaster on an empty series")
        self._series = clean
        self._sentiment_score = score_news_sentiment(self.news_provider.get_news(self.ticker))

    def predict(self, horizon: int) -> pd.DataFrame:
        if self._series is None:
            raise RuntimeError("Call fit before predict")
        if horizon <= 0:
            raise ValueError("horizon must be positive")

        last_price = float(self._series.iloc[-1])
        last_date = pd.Timestamp(self._series.index[-1])
        returns = self._series.pct_change().dropna()
        volatility = float(returns.tail(63).std(skipna=True) or 0.0)
        drift = self._daily_drift(returns)
        steps = np.arange(1, horizon + 1)
        future_dates = pd.bdate_range(last_date + pd.offsets.BDay(1), periods=horizon)
        predictions = last_price * np.exp(drift * steps)
        interval_width = last_price * volatility * np.sqrt(steps) * 1.65
        lower = np.maximum(predictions - interval_width, 0.0)
        upper = predictions + interval_width
        return pd.DataFrame(
            {
                "target_date": future_dates.date,
                "predicted_value": predictions,
                "lower_bound": lower,
                "upper_bound": upper,
                "model_name": self.model_name,
                "horizon": steps,
            }
        )

    def _daily_drift(self, returns: pd.Series) -> float:
        short_momentum = float(returns.tail(20).mean() or 0.0)
        medium_momentum = float(returns.tail(63).mean() or 0.0)
        rsi_adjustment = _rsi_adjustment(self._series)
        sentiment_adjustment = self._sentiment_score * 0.0006
        raw_drift = 0.55 * short_momentum + 0.35 * medium_momentum + rsi_adjustment
        bounded = raw_drift + sentiment_adjustment
        if not math.isfinite(bounded):
            return 0.0
        return max(min(bounded, self.max_daily_drift), -self.max_daily_drift)


def score_news_sentiment(items: list[NewsItem]) -> float:
    if not items:
        return 0.0
    positive = {
        "beat",
        "beats",
        "upgrade",
        "raises",
        "raised",
        "growth",
        "record",
        "surge",
        "jumps",
        "rally",
        "strong",
        "profit",
        "approval",
        "launch",
        "partnership",
        "buy",
        "outperform",
    }
    negative = {
        "miss",
        "misses",
        "downgrade",
        "cuts",
        "cut",
        "falls",
        "drops",
        "lawsuit",
        "probe",
        "weak",
        "loss",
        "warning",
        "sell",
        "underperform",
        "delay",
        "risk",
    }
    scores: list[float] = []
    for item in items:
        text = f"{item.title} {item.summary or ''}".lower()
        positive_hits = sum(1 for word in positive if word in text)
        negative_hits = sum(1 for word in negative if word in text)
        if positive_hits or negative_hits:
            scores.append((positive_hits - negative_hits) / max(positive_hits + negative_hits, 1))
    if not scores:
        return 0.0
    return max(min(sum(scores) / len(scores), 1.0), -1.0)


def _rsi_adjustment(series: pd.Series | None) -> float:
    if series is None or len(series) < 15:
        return 0.0
    delta = series.diff().dropna().tail(14)
    gains = delta.clip(lower=0).mean()
    losses = -delta.clip(upper=0).mean()
    if losses == 0:
        rsi = 100.0
    else:
        rsi = 100 - (100 / (1 + gains / losses))
    if math.isnan(float(rsi)):
        return 0.0
    if rsi > 70:
        return -0.0005
    if rsi < 30:
        return 0.0005
    return 0.0
