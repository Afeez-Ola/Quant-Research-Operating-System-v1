"""Deterministic, dependency-light financial analytics."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from qros.risk import metrics


def _finite(value: Any, name: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def portfolio_summary(positions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Calculate position values, total market value, and weights."""
    if not positions:
        raise ValueError("positions must not be empty")
    values: list[dict[str, Any]] = []
    for position in positions:
        symbol = str(position.get("symbol", "")).strip().upper()
        if not symbol:
            raise ValueError("each position requires a symbol")
        quantity = _finite(position.get("quantity"), "quantity")
        price = _finite(position.get("price"), "price")
        if price < 0:
            raise ValueError("price cannot be negative")
        values.append({"symbol": symbol, "market_value": quantity * price})
    total = sum(item["market_value"] for item in values)
    if total == 0:
        raise ValueError("portfolio market value cannot be zero")
    weights: dict[str, float] = {}
    for item in values:
        weights[item["symbol"]] = weights.get(item["symbol"], 0.0) + item["market_value"] / total
    return {"market_value": total, "positions": values, "weights": weights}


def historical_var(
    returns: Sequence[float], confidence: float = 0.95, value: float = 1.0
) -> dict[str, Any]:
    """Calculate historical Value at Risk and Expected Shortfall from periodic returns."""
    confidence = _finite(confidence, "confidence")
    value = _finite(value, "value")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    if value <= 0:
        raise ValueError("value must be positive")
    samples = [_finite(item, "return") for item in returns]
    if len(samples) < 2:
        raise ValueError("returns require at least two finite observations")
    return {
        "confidence": confidence,
        "value": value,
        "var": max(0.0, metrics.historical_var(samples, confidence) * value),
        "expected_shortfall": max(0.0, metrics.expected_shortfall(samples, confidence) * value),
        "observations": len(samples),
        "method": "historical",
    }


def expected_credit_loss(
    exposures: Sequence[Mapping[str, Any]],
    discount_rate: float = 0.0,
    horizon_years: float = 1.0,
) -> dict[str, Any]:
    """Calculate simplified IFRS 9-style ECL as EAD × PD × LGD."""
    if not exposures:
        raise ValueError("exposures must not be empty")
    discount_rate = _finite(discount_rate, "discount_rate")
    horizon_years = _finite(horizon_years, "horizon_years")
    if discount_rate <= -1 or horizon_years < 0:
        raise ValueError("invalid discount assumptions")
    rows = []
    total = 0.0
    for index, exposure in enumerate(exposures):
        ead = _finite(exposure.get("exposure"), "exposure")
        pd = _finite(exposure.get("probability_of_default"), "probability_of_default")
        lgd = _finite(exposure.get("loss_given_default"), "loss_given_default")
        if ead < 0 or not 0 <= pd <= 1 or not 0 <= lgd <= 1:
            raise ValueError("EAD must be non-negative and PD/LGD must be in [0, 1]")
        loss = ead * pd * lgd
        total += loss
        rows.append({"id": exposure.get("id", str(index + 1)), "ecl": loss})
    discounted = total / ((1 + discount_rate) ** horizon_years)
    return {"undiscounted_ecl": total, "discounted_ecl": discounted, "exposures": rows}


def stress_test(
    positions: Sequence[Mapping[str, Any]], scenario: Mapping[str, Any]
) -> dict[str, Any]:
    """Apply compounded market, sector, and symbol shocks to a portfolio."""
    base = portfolio_summary(positions)
    market_shock = _finite(scenario.get("market_shock", 0), "market_shock")
    sector_shocks = scenario.get("sector_shocks", {})
    symbol_shocks = scenario.get("symbol_shocks", {})
    stressed_positions = []
    stressed_total = 0.0
    for position in positions:
        symbol = str(position["symbol"]).strip().upper()
        sector = str(position.get("sector", "")).lower()
        original = _finite(position["quantity"], "quantity") * _finite(position["price"], "price")
        shocks = (
            market_shock,
            _finite(sector_shocks.get(sector, 0), "sector shock"),
            _finite(symbol_shocks.get(symbol, 0), "symbol shock"),
        )
        if min(shocks) < -1:
            raise ValueError("shocks cannot be below -100%")
        multiplier = math.prod(1 + shock for shock in shocks)
        stressed = original * multiplier
        stressed_total += stressed
        stressed_positions.append(
            {"symbol": symbol, "base_value": original, "stressed_value": stressed}
        )
    loss = base["market_value"] - stressed_total
    return {
        "base_value": base["market_value"],
        "stressed_value": stressed_total,
        "loss": loss,
        "loss_percent": loss / base["market_value"],
        "positions": stressed_positions,
    }
