from __future__ import annotations

import pandas as pd

from qros.database.models import Price
from qros.database.session import session_scope


def load_adjusted_close(ticker: str, db_url: str | None = None) -> pd.Series:
    with session_scope(db_url) as session:
        rows = (
            session.query(Price.date, Price.adjusted_close)
            .filter(Price.ticker == ticker, Price.adjusted_close.isnot(None))
            .order_by(Price.date)
            .all()
        )
    series = pd.Series({row.date: row.adjusted_close for row in rows}, name=ticker, dtype="float64")
    series.index = pd.to_datetime(series.index)
    return series.dropna()


def load_adjusted_close_frame(tickers: list[str], db_url: str | None = None) -> pd.DataFrame:
    return pd.concat(
        [load_adjusted_close(ticker, db_url) for ticker in tickers], axis=1
    ).sort_index()
