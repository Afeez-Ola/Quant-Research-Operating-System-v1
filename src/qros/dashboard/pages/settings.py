from __future__ import annotations

import streamlit as st

from qros.broker.factory import load_trading212_environment, trading212_credentials_configured
from qros.config import load_assets, load_settings
from qros.dashboard import data
from qros.dashboard.components import format_date, metric_card, section_header
from qros.forecasting.timesfm_model import TimesFMForecaster, TimesFMUnavailableError


def render() -> None:
    section_header("Settings", "Local runtime, warehouse health, broker status, and model availability.")
    settings = load_settings()
    counts = data.database_counts()
    cols = st.columns(6)
    with cols[0]:
        metric_card("Database", settings.database.url)
    with cols[1]:
        metric_card("Assets", str(counts["assets"]))
    with cols[2]:
        metric_card("Price Rows", f"{counts['price_rows']:,}")
    with cols[3]:
        metric_card("Forecasts", f"{counts['forecasts']:,}")
    with cols[4]:
        metric_card("Research Items", f"{counts['research_items']:,}")
    with cols[5]:
        metric_card("Last Update", format_date(data.latest_update_timestamp()))
    try:
        TimesFMForecaster()._load_model(1)
        timesfm_status = "Ready"
    except TimesFMUnavailableError:
        timesfm_status = "Unavailable"
    st.info(f"TimesFM status: {timesfm_status}")
    broker_env = load_trading212_environment().value
    broker_status = "Configured" if trading212_credentials_configured() else "Not configured"
    st.info(f"Trading 212 ({broker_env}): {broker_status}")
    if trading212_credentials_configured():
        st.caption("Use `qros broker account` or `qros broker positions` to fetch live data.")
    st.text_area("Tracked assets", value=str(load_assets()), height=220)
    st.code(f"SEC User-Agent: {settings.sec.user_agent}")


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    bootstrap_page("Settings")
    render()
