from __future__ import annotations

import pandas as pd


def apply_static_weights(returns_df: pd.DataFrame, weights: pd.Series) -> pd.Series:
    aligned_weights = weights.reindex(returns_df.columns).fillna(0.0)
    return returns_df.fillna(0.0).dot(aligned_weights)
