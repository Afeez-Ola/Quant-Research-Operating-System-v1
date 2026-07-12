from __future__ import annotations

import numpy as np
import pandas as pd

from qros.portfolio.optimization import (
    equal_weight_portfolio,
    maximum_sharpe_portfolio,
    minimum_variance_portfolio,
)
from qros.portfolio.risk import expected_shortfall, historical_var


def test_historical_var_and_expected_shortfall() -> None:
    returns = pd.Series([0.02, -0.01, -0.05, 0.03, -0.10])

    var = historical_var(returns, confidence_level=0.8)
    es = expected_shortfall(returns, confidence_level=0.8)

    assert np.isclose(var, 0.06)
    assert np.isclose(es, 0.10)


def test_portfolio_weights_sum_to_one() -> None:
    returns = pd.DataFrame(
        {
            "A": [0.01, 0.02, -0.01, 0.03],
            "B": [0.00, 0.01, 0.02, -0.01],
            "C": [0.02, -0.02, 0.01, 0.01],
        }
    )

    equal = equal_weight_portfolio(["A", "B", "C"])
    min_var = minimum_variance_portfolio(returns)
    max_sharpe = maximum_sharpe_portfolio(returns)

    assert np.isclose(equal.sum(), 1.0)
    assert np.isclose(min_var.sum(), 1.0)
    assert np.isclose(max_sharpe.sum(), 1.0)
    assert (min_var >= 0).all()
    assert (max_sharpe >= 0).all()
