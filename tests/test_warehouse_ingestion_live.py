from __future__ import annotations

import os

import pytest

from qros.data.ingestion import fetch_fred_csv

pytestmark = pytest.mark.live


@pytest.mark.skipif(os.environ.get("QROS_OFFLINE") == "1", reason="offline mode")
def test_live_fred_csv_smoke() -> None:
    rows = fetch_fred_csv("VIXCLS")
    assert rows
    assert rows[-1].series_id == "VIXCLS"


@pytest.mark.skipif(os.environ.get("QROS_OFFLINE") == "1", reason="offline mode")
def test_live_yfinance_smoke() -> None:
    import yfinance as yf

    frame = yf.download("AAPL", period="5d", interval="1d", auto_adjust=False, progress=False)
    assert not frame.empty


@pytest.mark.skipif(os.environ.get("QROS_OFFLINE") == "1", reason="offline mode")
def test_live_yfinance_fundamentals_smoke() -> None:
    import yfinance as yf

    ticker = yf.Ticker("AAPL")
    assert isinstance(ticker.info, dict)
