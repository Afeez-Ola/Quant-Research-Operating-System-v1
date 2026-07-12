from __future__ import annotations

import plotly.express as px
import streamlit as st

from qros.dashboard import data
from qros.dashboard.components import format_percent, metric_card, section_header
from qros.portfolio.risk import expected_shortfall, historical_var, max_drawdown


def render(default_ticker: str) -> None:
    section_header("Risk Console", "Volatility, drawdowns, tail loss, and cross-asset concentration.")
    ticker = data.normalize_ticker(st.text_input("Instrument", value=default_ticker))
    if st.button("Refresh risk history", key="risk_fetch"):
        rows = data.fetch_free_price_history(ticker)
        if rows:
            st.success(f"Saved {rows:,} rows for {ticker}.")
        else:
            st.error("No data found.")
    frame = data.price_history_frame(ticker)
    if len(frame) < 30:
        st.info("Not enough local data for risk analytics yet.")
        return
    returns = frame["return"].dropna()
    metrics = st.columns(6)
    with metrics[0]:
        metric_card("Annualized Vol", format_percent(float(returns.std() * (252**0.5))))
    with metrics[1]:
        metric_card("VaR 95%", format_percent(historical_var(returns)))
    with metrics[2]:
        metric_card("Expected Shortfall", format_percent(expected_shortfall(returns)))
    with metrics[3]:
        metric_card("Max Drawdown", format_percent(max_drawdown(returns)))
    with metrics[4]:
        metric_card("Skewness", f"{returns.skew():.2f}")
    with metrics[5]:
        metric_card("Kurtosis", f"{returns.kurtosis():.2f}")
    vol = data.volatility(ticker)
    if not vol.empty:
        st.plotly_chart(
            px.line(
                vol, x="date", y=["rolling_vol_21", "rolling_vol_63"], title="Rolling volatility term structure"
            ),
            width="stretch",
        )
    drawdown = (1 + returns).cumprod()
    drawdown = drawdown / drawdown.cummax() - 1
    st.plotly_chart(px.line(x=drawdown.index, y=drawdown.values, title="Peak-to-trough drawdown"), width="stretch")
    st.plotly_chart(px.histogram(returns, nbins=60, title="Return distribution"), width="stretch")
    matrix = data.tracked_price_matrix(data.available_tickers()[:12]).pct_change().dropna(how="all")
    if not matrix.empty:
        st.plotly_chart(
            px.imshow(matrix.corr(), title="Correlation Heatmap", text_auto=".2f"), width="stretch"
        )


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    context = bootstrap_page("Risk")
    render(context.quick_ticker)
