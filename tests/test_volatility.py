from __future__ import annotations

import numpy as np
import pandas as pd

from qros.features.volatility import rolling_volatility


def test_rolling_volatility_annualized() -> None:
    returns = pd.Series([0.01, 0.02, -0.01, 0.03])

    result = rolling_volatility(returns, window=2)

    expected = returns.rolling(2).std() * np.sqrt(252)
    pd.testing.assert_series_equal(result, expected)
