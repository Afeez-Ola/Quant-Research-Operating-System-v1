from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def portfolio_return(weights: np.ndarray, expected_returns: pd.Series | np.ndarray) -> float:
    return float(np.dot(weights, np.asarray(expected_returns)))


def portfolio_volatility(
    weights: np.ndarray, covariance_matrix: pd.DataFrame | np.ndarray
) -> float:
    covariance = np.asarray(covariance_matrix)
    return float(np.sqrt(weights.T @ covariance @ weights))


def sharpe_ratio(
    weights: np.ndarray,
    expected_returns: pd.Series | np.ndarray,
    covariance_matrix: pd.DataFrame | np.ndarray,
    risk_free_rate: float = 0.0,
) -> float:
    volatility = portfolio_volatility(weights, covariance_matrix)
    if volatility == 0:
        return float("nan")
    return (portfolio_return(weights, expected_returns) - risk_free_rate) / volatility


def max_drawdown(portfolio_returns: pd.Series) -> float:
    cumulative = (1 + portfolio_returns.astype("float64")).cumprod()
    running_max = cumulative.cummax()
    drawdowns = cumulative / running_max - 1
    return float(drawdowns.min())


def historical_var(returns: pd.Series, confidence_level: float = 0.95) -> float:
    losses = -returns.astype("float64").dropna()
    if losses.empty:
        return float("nan")
    return float(np.quantile(losses, confidence_level))


def expected_shortfall(returns: pd.Series, confidence_level: float = 0.95) -> float:
    losses = -returns.astype("float64").dropna()
    if losses.empty:
        return float("nan")
    var = historical_var(returns, confidence_level)
    tail_losses = losses[losses >= var]
    return float(tail_losses.mean()) if not tail_losses.empty else var
