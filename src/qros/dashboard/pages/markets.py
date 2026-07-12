from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from qros.dashboard import data
from qros.dashboard.components import format_currency, format_percent, metric_card, section_header
from qros.portfolio.risk import max_drawdown


def render(default_ticker: str) -> None:
    section_header("Market Tape", "Search any Yahoo Finance ticker and inspect the local price trail.")
    ticker = data.normalize_ticker(st.text_input("Instrument", value=default_ticker))
    if st.button("Refresh price history", key="markets_fetch"):
        rows = data.fetch_free_price_history(ticker)
        if rows:
            st.success(f"Saved {rows:,} rows for {ticker}.")
        else:
            st.error("No data found.")
    frame = data.price_history_frame(ticker)
    if frame.empty:
        st.info("No local history for this ticker yet. Refresh price history to load it.")
        return
    min_date = pd.Timestamp(frame["date"].min()).date()
    max_date = pd.Timestamp(frame["date"].max()).date()
    selected_range = st.date_input(
        "Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date
    )
    if isinstance(selected_range, tuple) and len(selected_range) == 2:
        start, end = selected_range
        frame = frame[
            (pd.to_datetime(frame["date"]).dt.date >= start)
            & (pd.to_datetime(frame["date"]).dt.date <= end)
        ]
    returns = frame["return"].dropna()
    metrics = st.columns(6)
    latest = frame.iloc[-1]
    with metrics[0]:
        metric_card("Latest Price", format_currency(latest["adjusted_close"]))
    with metrics[1]:
        metric_card("Daily Return", format_percent(returns.iloc[-1] if not returns.empty else None))
    with metrics[2]:
        metric_card("Weekly Return", format_percent(_period_return(frame, 5)))
    with metrics[3]:
        metric_card("Monthly Return", format_percent(_period_return(frame, 21)))
    with metrics[4]:
        metric_card("YTD Return", format_percent(_ytd_return(frame)))
    with metrics[5]:
        metric_card(
            "Max Drawdown", format_percent(max_drawdown(returns)) if not returns.empty else "N/A"
        )
    st.plotly_chart(
        px.line(frame, x="date", y="adjusted_close", title=f"{ticker} price path"),
        width="stretch",
    )
    st.plotly_chart(
        px.bar(frame.tail(120), x="date", y="return", title="Recent daily return tape"),
    )
    with st.expander("Show raw data"):
        st.dataframe(frame.tail(500), width="stretch", hide_index=True)


def _period_return(frame: pd.DataFrame, periods: int) -> float | None:
    if len(frame) <= periods:
        return None
    return float(frame["adjusted_close"].iloc[-1] / frame["adjusted_close"].iloc[-periods - 1] - 1)


def _ytd_return(frame: pd.DataFrame) -> float | None:
    current_year = pd.Timestamp(frame["date"].iloc[-1]).year
    ytd = frame[pd.to_datetime(frame["date"]).dt.year == current_year]
    if len(ytd) < 2:
        return None
    return float(ytd["adjusted_close"].iloc[-1] / ytd["adjusted_close"].iloc[0] - 1)


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    context = bootstrap_page("Markets")
    render(context.quick_ticker)
