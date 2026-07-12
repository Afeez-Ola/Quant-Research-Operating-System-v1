from __future__ import annotations

import statistics
from math import sqrt
from statistics import NormalDist


def parametric_var(
    returns: list[float],
    confidence_level: float = 0.95,
    horizon_days: int = 10,
) -> float:
    if not returns:
        raise ValueError("returns cannot be empty")
    mean = statistics.fmean(returns)
    volatility = statistics.stdev(returns) if len(returns) > 1 else 0.0
    z_score = NormalDist().inv_cdf(confidence_level)
    return float(-(mean * horizon_days - z_score * volatility * sqrt(horizon_days)))


def historical_var(returns: list[float], confidence_level: float = 0.95) -> float:
    if not returns:
        raise ValueError("returns cannot be empty")
    losses = sorted(-value for value in returns)
    index = min(int(confidence_level * len(losses)), len(losses) - 1)
    return float(losses[index])


def expected_shortfall(returns: list[float], confidence_level: float = 0.95) -> float:
    value_at_risk = historical_var(returns, confidence_level)
    tail_losses = [-value for value in returns if -value >= value_at_risk]
    return float(statistics.fmean(tail_losses)) if tail_losses else value_at_risk
