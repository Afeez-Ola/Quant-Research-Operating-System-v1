from __future__ import annotations

# ruff: noqa: E402, I001

import sys
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[2]
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

import streamlit as st

from qros.config import load_settings
from qros.dashboard import data
from qros.dashboard.components import format_date, sidebar_brand
from qros.dashboard.pages import (
    dashboard,
    forecasts,
    markets,
    portfolio,
    reports,
    research,
    risk,
    settings,
)
from qros.dashboard.styles import apply_theme
from qros.database.migrations import init_and_seed


def main() -> None:
    init_and_seed()
    app_settings = load_settings()
    st.set_page_config(page_title=app_settings.dashboard.title, layout="wide")
    apply_theme()

    tickers = data.available_tickers()
    default_ticker = "SPY" if "SPY" in tickers else (tickers[0] if tickers else "SPY")
    default_portfolio = tickers[: min(6, len(tickers))]
    last_update = data.latest_update_timestamp()

    with st.sidebar:
        sidebar_brand(format_date(last_update))
        quick_ticker = data.normalize_ticker(
            st.text_input("Ticker command", value=default_ticker, placeholder="SPY, AAPL, ALAB…")
        )
        if data.price_history_frame(quick_ticker).empty:
            st.warning(f"{quick_ticker}: no local prices")
            if st.button("Fetch quick ticker", key="sidebar_fetch"):
                rows = data.fetch_free_price_history(quick_ticker)
                st.success(f"Saved {rows:,} rows.")
        else:
            st.success(f"{quick_ticker}: data ready")
        st.markdown("### Workspace")
        page = st.radio(
            "Navigation",
            [
                "Command Center",
                "Market Tape",
                "Forecast Lab",
                "Risk Console",
                "Portfolio Desk",
                "Research Intelligence",
                "Report Vault",
                "Settings",
            ],
            label_visibility="collapsed",
        )

    if page == "Command Center":
        dashboard.render()
    elif page == "Market Tape":
        markets.render(quick_ticker)
    elif page == "Forecast Lab":
        forecasts.render(quick_ticker)
    elif page == "Risk Console":
        risk.render(quick_ticker)
    elif page == "Portfolio Desk":
        portfolio.render(default_portfolio)
    elif page == "Research Intelligence":
        research.render(quick_ticker)
    elif page == "Report Vault":
        reports.render()
    elif page == "Settings":
        settings.render()


if __name__ == "__main__":
    main()
