from __future__ import annotations

import pandas as pd
import streamlit as st

from qros.config import PROJECT_ROOT
from qros.dashboard import data
from qros.dashboard.components import (
    format_date,
    format_percent,
    hero,
    metric_card,
    render_ticker_info_panel,
    section_header,
    ticker_card,
)

MARKET_CARDS = {
    "SPY": "S&P 500",
    "QQQ": "NASDAQ",
    "^GDAXI": "DAX",
    "EURUSD=X": "EUR/USD",
    "GC=F": "Gold",
    "CL=F": "Oil",
    "BTC-USD": "BTC",
}


def render() -> None:
    counts = data.database_counts()
    last_update = data.latest_update_timestamp()
    hero(
        "Market command, without the noise.",
        "A private research cockpit for prices, macro regime, forecasts, portfolio risk, and source-backed intelligence.",
        [
            "Private local mode",
            "SQLite",
            f"Data updated: {format_date(last_update)}",
            f"Assets tracked: {counts['assets']}",
            f"Forecasts: {counts['forecasts']}",
            f"Reports: {len(list((PROJECT_ROOT / 'data/reports').glob('*.md')))}",
        ],
    )
    prices = data.latest_prices()
    section_header("Market Tape", "Latest tracked prices, daily moves, and clickable movers.")
    if prices.empty:
        st.info("No market data yet. Run ingestion or fetch a ticker from the Markets page.")
    else:
        market_cols = st.columns(4)
        for index, (ticker, label) in enumerate(MARKET_CARDS.items()):
            row = prices[prices["ticker"] == ticker]
            with market_cols[index % 4]:
                if row.empty:
                    ticker_card(ticker, label, None, None)
                else:
                    latest = row.iloc[0]
                    ticker_card(ticker, label, latest["adjusted_close"], latest["daily_return"])

        movers = prices.dropna(subset=["daily_return"]).sort_values("daily_return", ascending=False)
        gainers_df = _mover_view(movers.head(5))
        losers_df = _mover_view(movers.tail(5).sort_values("daily_return"))
        gainers_raw = movers.head(5)["ticker"].tolist()
        losers_raw = movers.tail(5).sort_values("daily_return")["ticker"].tolist()
        gainers, losers = st.columns(2)
        with gainers:
            section_header("Leaders")
            g_event = st.dataframe(
                gainers_df, width="stretch", hide_index=True,
                on_select="rerun", selection_mode="single-row", key="dash_gainers",
            )
            if g_event.selection.rows:
                with st.container(border=True):
                    render_ticker_info_panel(gainers_raw[g_event.selection.rows[0]])
        with losers:
            section_header("Laggards")
            l_event = st.dataframe(
                losers_df, width="stretch", hide_index=True,
                on_select="rerun", selection_mode="single-row", key="dash_losers",
            )
            if l_event.selection.rows:
                with st.container(border=True):
                    render_ticker_info_panel(losers_raw[l_event.selection.rows[0]])

    section_header("Macro Regime", "VIX-driven posture used to adjust sizing, actions, and forecast bands.")
    regime = data.macro_risk_regime()
    regime_icons = {
        "Risk-on / calm": "🟢",
        "Neutral / normal": "🟡",
        "Risk-off / elevated": "🟠",
        "Stress / crisis": "🔴",
        "Unknown": "⚪",
    }
    macro_cols = st.columns(4)
    with macro_cols[0]:
        metric_card("Regime", f"{regime_icons.get(regime.name, '⚪')} {regime.name}")
    with macro_cols[1]:
        metric_card("VIX", f"{regime.vix:.1f}" if regime.vix is not None else "N/A")
    with macro_cols[2]:
        metric_card("Exposure", format_percent(regime.exposure_multiplier))
    with macro_cols[3]:
        metric_card("Forecast Bands", f"{regime.forecast_band_multiplier:.2f}×")
    st.caption(
        f"{regime.description} QROS uses this to scale position sizing, adjust confidence bands, "
        "and downgrade aggressive trade signals in risk-off regimes."
    )

    section_header("Risk Surface")
    vol_rows = []
    for ticker in data.available_tickers():
        vol = data.volatility(ticker)
        if not vol.empty:
            latest_vol = vol.dropna(subset=["rolling_vol_21"]).tail(1)
            if not latest_vol.empty:
                vol_rows.append((ticker, float(latest_vol.iloc[0]["rolling_vol_21"])))
    risk_cols = st.columns(3)
    if vol_rows:
        vol_frame = pd.DataFrame(vol_rows, columns=["ticker", "volatility"]).sort_values(
            "volatility"
        )
        with risk_cols[0]:
            metric_card(
                "Highest Volatility",
                vol_frame.iloc[-1]["ticker"],
                format_percent(vol_frame.iloc[-1]["volatility"]),
            )
        with risk_cols[1]:
            metric_card(
                "Lowest Volatility",
                vol_frame.iloc[0]["ticker"],
                format_percent(vol_frame.iloc[0]["volatility"]),
            )
        with risk_cols[2]:
            metric_card("Average Volatility", format_percent(float(vol_frame["volatility"].mean())))
    else:
        st.info("Run `qros compute-features` to populate risk snapshots.")

    section_header("Forecast Queue")
    forecast_rows = []
    for ticker in data.available_tickers():
        frame = data.forecasts(ticker)
        if not frame.empty:
            first = frame.sort_values("horizon").iloc[0]
            forecast_rows.append(
                {
                    "Ticker": ticker,
                    "Model": first["model_name"],
                    "Next Target": first["target_date"],
                    "Prediction": first["predicted_value"],
                }
            )
    if forecast_rows:
        fc_df = pd.DataFrame(forecast_rows).head(8)
        fc_raw = fc_df["Ticker"].tolist()
        fc_event = st.dataframe(
            fc_df, width="stretch", hide_index=True,
            on_select="rerun", selection_mode="single-row", key="dash_forecasts",
        )
        if fc_event.selection.rows:
            with st.container(border=True):
                render_ticker_info_panel(fc_raw[fc_event.selection.rows[0]])
    else:
        st.info("No forecasts stored yet. Generate one from the Forecasts page.")


def _mover_view(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["Ticker", "Price", "Daily Return"])
    view = frame[["ticker", "adjusted_close", "daily_return"]].copy()
    view["adjusted_close"] = view["adjusted_close"].map(lambda value: f"{value:,.2f}")
    view["daily_return"] = view["daily_return"].map(format_percent)
    return view.rename(
        columns={"ticker": "Ticker", "adjusted_close": "Price", "daily_return": "Daily Return"}
    )


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    bootstrap_page("Dashboard")
    render()
