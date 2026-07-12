from __future__ import annotations

import pandas as pd


def moving_average(series: pd.Series, window: int) -> pd.Series:
    return series.astype("float64").rolling(window=window).mean()


def relative_strength_index(series: pd.Series, window: int = 14) -> pd.Series:
    changes = series.astype("float64").diff()
    gains = changes.clip(lower=0)
    losses = -changes.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    relative_strength = avg_gain / avg_loss.replace(0, pd.NA)
    return 100 - (100 / (1 + relative_strength))


def z_score(series: pd.Series, window: int = 20) -> pd.Series:
    rolling = series.astype("float64").rolling(window=window)
    return (series - rolling.mean()) / rolling.std()
