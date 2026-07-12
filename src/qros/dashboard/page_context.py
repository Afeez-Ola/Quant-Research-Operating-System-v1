"""Shared setup for Streamlit's native multipage entrypoints."""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from qros.config import load_settings
from qros.dashboard import data
from qros.dashboard.components import format_date, status_badge
from qros.dashboard.styles import apply_theme
from qros.database.migrations import init_and_seed


@dataclass(frozen=True)
class PageContext:
    tickers: list[str]
    quick_ticker: str
    default_portfolio: list[str]


def bootstrap_page(page_title: str) -> PageContext:
    """Initialize one Streamlit native page and return shared dashboard state."""
    init_and_seed()
    settings = load_settings()
    st.set_page_config(page_title=f"{settings.dashboard.title} - {page_title}", layout="wide")
    apply_theme()

    tickers = data.available_tickers()
    default_ticker = "SPY" if "SPY" in tickers else (tickers[0] if tickers else "SPY")
    default_portfolio = tickers[: min(6, len(tickers))]

    with st.sidebar:
        st.markdown("## QROS")
        st.caption("Quant Research Operating System")
        st.markdown(status_badge("Local Mode") + status_badge("SQLite"), unsafe_allow_html=True)
        st.caption(f"Last data update: {format_date(data.latest_update_timestamp())}")
        quick_ticker = data.normalize_ticker(
            st.text_input("Quick ticker search", value=default_ticker, key=f"{page_title}_ticker")
        )
        if data.price_history_frame(quick_ticker).empty:
            st.warning(f"No local prices for {quick_ticker}")
            if st.button("Fetch quick ticker", key=f"{page_title}_fetch"):
                rows = data.fetch_free_price_history(quick_ticker)
                st.success(f"Saved {rows:,} rows.")
        else:
            st.success(f"{quick_ticker} data available")

    return PageContext(
        tickers=tickers,
        quick_ticker=quick_ticker,
        default_portfolio=default_portfolio,
    )
