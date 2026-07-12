from __future__ import annotations

import pandas as pd
import streamlit as st

from qros.dashboard import data
from qros.dashboard.broker_ui import agent_available, render_trade_approval
from qros.dashboard.components import filing_table, link_card, news_card, section_header
from qros.research.research_service import load_research_snapshot, update_research_for_ticker
from qros.research.source_registry import get_company_source


def render(default_ticker: str) -> None:
    section_header(
        "Research Intelligence", "Company source documents, filings, headlines, macro posture, and AI-readable context."
    )
    ticker = data.normalize_ticker(st.text_input("Research instrument", value=default_ticker))
    with st.expander("External API status", expanded=False):
        if st.button("Check FRED + Alpha Vantage", key="research_api_status"):
            status = data.external_api_status(ticker)
            col_a, col_b = st.columns(2)
            with col_a:
                st.metric(
                    "FRED key",
                    "Configured" if status["fred_key_configured"] else "Missing",
                )
                fred_latest = status.get("fred_latest")
                if isinstance(fred_latest, dict):
                    st.caption(
                        f"Latest VIX: {fred_latest['value']} on {fred_latest['date']}"
                    )
            with col_b:
                st.metric(
                    "Alpha Vantage key",
                    "Configured" if status["alphavantage_key_configured"] else "Missing",
                )
                quote = status.get("alphavantage_quote")
                if isinstance(quote, dict):
                    st.caption(
                        f"{quote.get('ticker')}: {quote.get('price')} "
                        f"({quote.get('change_percent')}%)"
                    )
            errors = status.get("errors")
            if errors:
                st.warning("\n".join(str(error) for error in errors))
    with st.expander("Macro Risk Regime", expanded=False):
        regime = data.macro_risk_regime()
        regime_colours = {
            "Risk-on / calm": "🟢",
            "Neutral / normal": "🟡",
            "Risk-off / elevated": "🟠",
            "Stress / crisis": "🔴",
            "Unknown": "⚪",
        }
        icon = regime_colours.get(regime.name, "⚪")
        st.markdown(f"**{icon} {regime.name}**")
        cols = st.columns(3)
        with cols[0]:
            st.metric("VIX", f"{regime.vix:.1f}" if regime.vix is not None else "N/A")
        with cols[1]:
            st.metric("Exposure multiplier", f"{regime.exposure_multiplier:.0%}")
        with cols[2]:
            st.metric("Band multiplier", f"{regime.forecast_band_multiplier:.2f}×")
        st.caption(regime.description)
        st.markdown(
            "- Portfolio sizing is multiplied by the exposure multiplier.\n"
            "- Forecast confidence bands are widened or narrowed by the band multiplier.\n"
            "- Buy/Hold/Take-profit recommendations are downgraded in risk-off and stress regimes."
        )
        if regime.date:
            st.caption(f"VIX as of {regime.date}")

    if st.button("Refresh source dossier", key="research_update"):
        result = update_research_for_ticker(ticker)
        st.success(f"Research update status: {result.get('status')}")
    snapshot = load_research_snapshot(ticker)
    profile = snapshot["profile"]
    source = get_company_source(ticker) or {}
    if profile:
        st.markdown(
            f"""
            <div class="qros-card">
              <div class="qros-kicker">Company Header</div>
              <div class="qros-title">{profile.company_name or ticker}</div>
              <div class="qros-subtitle">{ticker} · CIK {profile.cik or "N/A"}</div>
              <div class="qros-card-detail">Last research update: {profile.updated_at}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.info(
            "No stored company profile yet. Refresh the source dossier to populate SEC and company data."
        )

    section_header("Official Links")
    link_cols = st.columns(4)
    links = [
        ("Official Website", source.get("website")),
        ("Investor Relations", source.get("investor_relations_url")),
        (
            "SEC Filings",
            (
                f"https://www.sec.gov/edgar/browse/?CIK={profile.cik}"
                if profile and profile.cik
                else None
            ),
        ),
        ("Annual Reports", source.get("annual_reports_url")),
        ("Press Releases", source.get("press_releases_url")),
        ("Earnings Calendar", source.get("investor_relations_url")),
    ]
    for index, (title, url) in enumerate(links):
        with link_cols[index % 4]:
            link_card(title, url)

    section_header("Latest SEC Filings")
    filings = pd.DataFrame(
        [
            {
                "filing_type": item.filing_type,
                "filing_date": item.filing_date,
                "accession_number": item.accession_number,
                "filing_url": item.filing_url,
            }
            for item in snapshot["filings"]
        ]
    )
    filing_table(filings)

    section_header("Latest Market News")
    with st.spinner(f"Fetching latest live headlines for {ticker}..."):
        latest_news = data.latest_market_news(ticker)
    if latest_news:
        for item in latest_news:
            news_card(item.title, item.source, item.url, item.published_at, item.summary)
    else:
        st.info("No live market headlines returned right now. Try again later or check the ticker.")

    section_header("Official News & Press Releases")
    items = snapshot["items"]
    if items:
        for item in items[:8]:
            news_card(item.title, item.source_name, item.url, item.published_at, item.summary)
    else:
        st.info("No official research items stored yet.")

    section_header("QROS Generated Summary")
    st.markdown(_summary(ticker, profile, snapshot), unsafe_allow_html=False)
    st.divider()
    if agent_available():
        if st.button("Run research agent for this ticker", key="research_run_agent"):
            with st.spinner(f"Running agent for {ticker}..."):
                from qros.agent.scheduler import run_once

                count = run_once([ticker])
            if count:
                st.success(f"Agent produced {count} new idea(s). Review them below.")
            else:
                st.info("Agent completed with no new actionable ideas for this ticker.")
    render_trade_approval(ticker=ticker)


def _summary(ticker: str, profile, snapshot: dict[str, object]) -> str:
    filings = snapshot["filings"]
    items = snapshot["items"]
    lines = [f"Ticker: {ticker}"]
    if profile:
        lines.append(f"Company: {profile.company_name or 'Data missing'}")
        lines.append(f"Investor relations: {profile.investor_relations_url or 'Data missing'}")
    else:
        lines.append("Company profile is missing.")
    lines.append(f"Recent official updates stored: {len(items)}")
    lines.append(f"Recent SEC filings stored: {len(filings)}")
    lines.append(
        "Price, volatility, and forecast notes are available on the Markets, Risk, and Forecasts pages."
    )
    lines.append("No facts are generated beyond locally stored official-source data.")
    return "\n\n".join(lines)


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    context = bootstrap_page("Research")
    render(context.quick_ticker)
