from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from qros.portfolio.risk import portfolio_volatility, sharpe_ratio

TRADING_DAYS = 252


def equal_weight_portfolio(tickers: list[str]) -> pd.Series:
    if not tickers:
        raise ValueError("tickers cannot be empty")
    return pd.Series(1 / len(tickers), index=tickers, name="weight")


def minimum_variance_portfolio(returns_df: pd.DataFrame) -> pd.Series:
    clean = returns_df.dropna(how="all").fillna(0.0)
    covariance = clean.cov() * TRADING_DAYS
    n_assets = len(clean.columns)
    result = minimize(
        lambda weights: portfolio_volatility(weights, covariance),
        x0=np.repeat(1 / n_assets, n_assets),
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n_assets,
        constraints={"type": "eq", "fun": lambda weights: np.sum(weights) - 1},
    )
    return _weights_to_series(result.x, clean.columns, "minimum_variance")


def maximum_sharpe_portfolio(returns_df: pd.DataFrame, risk_free_rate: float = 0.0) -> pd.Series:
    clean = returns_df.dropna(how="all").fillna(0.0)
    expected_returns = clean.mean() * TRADING_DAYS
    covariance = clean.cov() * TRADING_DAYS
    n_assets = len(clean.columns)
    result = minimize(
        lambda weights: -sharpe_ratio(weights, expected_returns, covariance, risk_free_rate),
        x0=np.repeat(1 / n_assets, n_assets),
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n_assets,
        constraints={"type": "eq", "fun": lambda weights: np.sum(weights) - 1},
    )
    return _weights_to_series(result.x, clean.columns, "maximum_sharpe")


def _weights_to_series(weights: np.ndarray, tickers: pd.Index, name: str) -> pd.Series:
    clipped = np.clip(weights, 0.0, 1.0)
    normalized = clipped / clipped.sum()
    return pd.Series(normalized, index=tickers, name=name)
