from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class ForecastModel(ABC):
    model_name: str

    @abstractmethod
    def fit(self, series: pd.Series) -> None:
        pass

    @abstractmethod
    def predict(self, horizon: int) -> pd.DataFrame:
        pass
