from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_simple_returns(prices: pd.Series) -> pd.Series:
    return prices.astype("float64").pct_change()


def calculate_log_returns(prices: pd.Series) -> pd.Series:
    clean_prices = prices.astype("float64")
    return np.log(clean_prices / clean_prices.shift(1))


def calculate_returns_frame(price_df: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for ticker in price_df.columns:
        prices = price_df[ticker].dropna()
        returns = pd.DataFrame(
            {
                "ticker": ticker,
                "date": prices.index,
                "simple_return": calculate_simple_returns(prices),
                "log_return": calculate_log_returns(prices),
            }
        )
        frames.append(returns.dropna(subset=["simple_return", "log_return"]))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
