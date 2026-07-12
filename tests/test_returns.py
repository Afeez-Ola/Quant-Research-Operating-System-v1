from __future__ import annotations

import numpy as np
import pandas as pd

from qros.features.returns import calculate_log_returns, calculate_simple_returns


def test_calculate_simple_returns() -> None:
    prices = pd.Series([100.0, 110.0, 121.0])

    returns = calculate_simple_returns(prices)

    assert np.isnan(returns.iloc[0])
    assert np.isclose(returns.iloc[1], 0.1)
    assert np.isclose(returns.iloc[2], 0.1)


def test_calculate_log_returns() -> None:
    prices = pd.Series([100.0, 110.0])

    returns = calculate_log_returns(prices)

    assert np.isnan(returns.iloc[0])
    assert returns.iloc[1] == np.log(1.1)
