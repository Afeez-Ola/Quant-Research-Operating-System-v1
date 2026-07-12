from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def rolling_volatility(returns: pd.Series, window: int, annualize: bool = True) -> pd.Series:
    volatility = returns.astype("float64").rolling(window=window).std()
    return volatility * np.sqrt(TRADING_DAYS) if annualize else volatility


def calculate_volatility_frame(returns_df: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for ticker, group in returns_df.groupby("ticker"):
        ordered = group.sort_values("date").set_index("date")
        simple_returns = ordered["simple_return"]
        frames.append(
            pd.DataFrame(
                {
                    "ticker": ticker,
                    "date": simple_returns.index,
                    "rolling_vol_21": rolling_volatility(simple_returns, 21),
                    "rolling_vol_63": rolling_volatility(simple_returns, 63),
                    "rolling_vol_252": rolling_volatility(simple_returns, 252),
                }
            ).reset_index(drop=True)
        )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
