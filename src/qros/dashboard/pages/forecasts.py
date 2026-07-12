from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from qros.dashboard import data
from qros.dashboard.components import format_currency, format_percent, metric_card, section_header
from qros.forecasting.service import run_forecast_for_ticker


def render(default_ticker: str) -> None:
    section_header(
        "Forecast Lab", "Run private forecast scenarios with price context, news sentiment, and regime-aware bands."
    )
    st.caption("Experimental research output only — useful for scenario work, not a trading instruction.")
    ticker = data.normalize_ticker(st.text_input("Instrument", value=default_ticker))
    model_name = st.selectbox(
        "Model",
        ["sentiment_chart", "naive", "naive_moving_average", "timesfm"],
        help=(
            "sentiment_chart is a private local heuristic using price trend, volatility, "
            "RSI, and live Yahoo Finance headlines. It is not investment advice."
        ),
    )
    horizon = st.selectbox("Forecast horizon", [7, 14, 30, 60], index=2)
    fetch_col, run_col = st.columns(2)
    if fetch_col.button("Refresh price history", key="forecast_fetch"):
        rows = data.fetch_free_price_history(ticker)
        if rows:
            st.success(f"Saved {rows:,} rows for {ticker}.")
        else:
            st.error("No data found.")
    history = data.price_history_frame(ticker)
    if run_col.button("Run scenario", key="forecast_run"):
        try:
            forecast = run_forecast_for_ticker(ticker, model_name=model_name, horizon=int(horizon))
            st.success(f"Generated {len(forecast)} forecast rows for {ticker}.")
            history = data.price_history_frame(ticker)
        except Exception as exc:
            st.error(f"Forecast failed for {ticker}: {exc}")
    forecasts = data.forecasts(ticker)
    if not forecasts.empty:
        selected_models = {
            "sentiment_chart": ["sentiment_chart_private"],
            "private_sentiment_chart": ["sentiment_chart_private"],
            "naive": ["naive_last_value"],
            "timesfm": ["timesfm"],
        }.get(model_name, [model_name])
        model_forecasts = forecasts[forecasts["model_name"].isin(selected_models)]
        if not model_forecasts.empty:
            forecasts = model_forecasts
    if history.empty:
        st.info("No price history available. Enter any Yahoo Finance ticker and run a scenario.")
        return
    _forecast_chart(history, forecasts)
    if not forecasts.empty:
        latest = forecasts.sort_values("horizon").tail(1).iloc[0]
        last_price = float(history["adjusted_close"].iloc[-1])
        expected_move = latest["predicted_value"] / last_price - 1
        cols = st.columns(5)
        with cols[0]:
            metric_card("Terminal Price", format_currency(latest["predicted_value"]))
        with cols[1]:
            metric_card("Expected Move", format_percent(expected_move))
        with cols[2]:
            metric_card("Bear Case", format_currency(latest["lower_bound"]))
        with cols[3]:
            metric_card("Bull Case", format_currency(latest["upper_bound"]))
        with cols[4]:
            metric_card("Model", str(latest["model_name"]))
        with st.expander("Forecast table"):
            st.dataframe(forecasts, width="stretch", hide_index=True)
    else:
        st.info("No forecasts available yet. Run a model above.")


def _forecast_chart(history, forecasts) -> None:
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=history["date"].tail(252),
            y=history["adjusted_close"].tail(252),
            name="Historical",
            line={"color": "#60a5fa"},
        )
    )
    if not forecasts.empty:
        latest_date = forecasts["forecast_date"].max()
        forecast = forecasts[forecasts["forecast_date"] == latest_date].sort_values("horizon")
        figure.add_trace(
            go.Scatter(
                x=forecast["target_date"],
                y=forecast["predicted_value"],
                name="Forecast",
                line={"color": "#38bdf8"},
            )
        )
        figure.add_trace(
            go.Scatter(
                x=list(forecast["target_date"]) + list(forecast["target_date"])[::-1],
                y=list(forecast["upper_bound"]) + list(forecast["lower_bound"])[::-1],
                fill="toself",
                fillcolor="rgba(56,189,248,0.16)",
                line={"color": "rgba(255,255,255,0)"},
                name="Confidence band",
            )
        )
    figure.update_layout(
        title="Historical Price and Forecast Path", template="plotly_dark", height=420
    )
    st.plotly_chart(figure, width="stretch")


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    context = bootstrap_page("Forecasts")
    render(context.quick_ticker)
