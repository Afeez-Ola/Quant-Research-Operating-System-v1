"""Pure standard-library technical indicators for warehouse features."""

from __future__ import annotations

import math
import statistics

TRADING_DAYS = 252


def sma(values: list[float], window: int) -> float | None:
    """Simple moving average over the last ``window`` values."""

    if len(values) < window:
        return None
    return sum(values[-window:]) / window


def rsi(closes: list[float], window: int = 14) -> float | None:
    """Cutler RSI over the last ``window`` deltas."""

    if len(closes) < window + 1:
        return None
    deltas = [closes[index] - closes[index - 1] for index in range(1, len(closes))]
    sample = deltas[-window:]
    avg_gain = sum(delta for delta in sample if delta > 0) / window
    avg_loss = sum(-delta for delta in sample if delta < 0) / window
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    if avg_gain == 0:
        return 0.0
    relative_strength = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))


def atr(highs: list[float], lows: list[float], closes: list[float], window: int = 14) -> float | None:
    """Average true range over the last ``window`` true ranges."""

    if len(closes) < window + 1:
        return None
    true_ranges: list[float] = []
    for index in range(1, len(closes)):
        previous_close = closes[index - 1]
        true_ranges.append(
            max(
                highs[index] - lows[index],
                abs(highs[index] - previous_close),
                abs(lows[index] - previous_close),
            )
        )
    return sum(true_ranges[-window:]) / window


def annualized_volatility(closes: list[float], window: int = 20) -> float | None:
    """Annualized standard deviation of simple daily returns."""

    if len(closes) < window + 1:
        return None
    returns = [
        (closes[index] - closes[index - 1]) / closes[index - 1]
        for index in range(1, len(closes))
        if closes[index - 1] != 0
    ]
    sample = returns[-window:]
    if len(sample) < 2:
        return None
    return statistics.stdev(sample) * math.sqrt(TRADING_DAYS)


def week52_extremes(
    highs: list[float],
    lows: list[float],
    lookback: int = TRADING_DAYS,
) -> tuple[float | None, float | None]:
    """Trailing high and low over roughly one trading year."""

    if not highs or not lows:
        return None, None
    return max(highs[-lookback:]), min(lows[-lookback:])
