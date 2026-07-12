from __future__ import annotations

import math
from statistics import NormalDist, stdev

from qros.risk.metrics import expected_shortfall, historical_var, parametric_var


def test_parametric_var_matches_closed_form_normal_var() -> None:
    returns = [-0.01, 0.0, 0.01, 0.02, -0.02]
    confidence = 0.95
    horizon = 10
    z_score = NormalDist().inv_cdf(confidence)
    expected = -(sum(returns) / len(returns) * horizon - z_score * stdev(returns) * math.sqrt(horizon))

    assert math.isclose(parametric_var(returns, confidence, horizon), expected)


def test_historical_var_and_expected_shortfall_are_tail_losses() -> None:
    returns = [0.02, -0.01, -0.05, 0.03, -0.10]

    assert historical_var(returns, 0.8) == 0.10
    assert expected_shortfall(returns, 0.8) == 0.10
