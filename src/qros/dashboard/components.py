from __future__ import annotations

from datetime import date, datetime
from html import escape
from math import isnan
from typing import Any

import pandas as pd
import streamlit as st


def format_currency(value: float | int | None, decimals: int = 2, symbol: str = "zł") -> str:
    if value is None or pd.isna(value):
        return "N/A"
    absolute = abs(float(value))
    if absolute >= 1_000_000_000_000:
        return f"{symbol}{float(value) / 1_000_000_000_000:.2f}T"
    if absolute >= 1_000_000_000:
        return f"{symbol}{float(value) / 1_000_000_000:.2f}B"
    if absolute >= 1_000_000:
        return f"{symbol}{float(value) / 1_000_000:.2f}M"
    return f"{symbol}{float(value):,.{decimals}f}"


def format_percent(value: float | int | None, decimals: int = 2) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value):.{decimals}%}"


def format_number(value: float | int | None, decimals: int = 2) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value):,.{decimals}f}"


def format_date(value: date | datetime | pd.Timestamp | str | None) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def section_header(title: str, subtitle: str | None = None) -> None:
    st.markdown(f'<div class="qros-section">{escape(title)}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(
            f'<div class="qros-section-subtitle">{escape(subtitle)}</div>',
            unsafe_allow_html=True,
        )


def status_badge(label: str) -> str:
    return f'<span class="qros-badge">{escape(label)}</span>'


def sidebar_brand(last_update: str) -> None:
    st.markdown(
        f"""
        <div class="qros-sidebar-brand">
          <div class="qros-sidebar-mark">Q</div>
          <div class="qros-sidebar-title">QROS</div>
          <div class="qros-sidebar-subtitle">Private quant cockpit for markets, portfolio risk, and research.</div>
          <div class="qros-status-row">{status_badge("Local")} {status_badge("SQLite")} {status_badge(f"Updated {last_update}")}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def hero(title: str, subtitle: str, badges: list[str] | None = None) -> None:
    badge_html = "".join(status_badge(badge) for badge in (badges or []))
    st.markdown(
        f"""
        <div class="qros-hero">
          <div class="qros-kicker">QROS · Research terminal</div>
          <div class="qros-title">{escape(title)}</div>
          <div class="qros-subtitle">{escape(subtitle)}</div>
          <div style="margin-top:.75rem">{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(
    title: str, value: str, detail: str | None = None, trend: float | None = None
) -> None:
    trend_class = "qros-positive" if trend is not None and trend >= 0 else "qros-negative"
    trend_html = ""
    if trend is not None and not isnan(float(trend)):
        trend_html = f'<span class="{trend_class}">{format_percent(trend)}</span>'
    detail_html = f'<div class="qros-card-detail">{escape(detail)}</div>' if detail else ""
    st.markdown(
        f"""
        <div class="qros-card">
          <div class="qros-card-title">{escape(title)}</div>
          <div class="qros-card-value">{escape(value)}</div>
          <div class="qros-card-detail">{trend_html}</div>
          {detail_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def ticker_card(ticker: str, name: str, price: float | None, daily_return: float | None) -> None:
    direction = (
        "qros-positive" if daily_return is not None and daily_return >= 0 else "qros-negative"
    )
    st.markdown(
        f"""
        <div class="qros-card">
          <div class="qros-card-title">{escape(name)}</div>
          <div class="qros-card-value">{format_currency(price)}</div>
          <div class="{direction}">{escape(ticker)} · {format_percent(daily_return)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def link_card(title: str, url: str | None, detail: str | None = None) -> None:
    if url:
        body = f'<a href="{escape(url)}" target="_blank">{escape(title)}</a>'
    else:
        body = f"<span>{escape(title)}</span>"
    detail_text = detail or ("Official link available" if url else "Official link not available")
    st.markdown(
        f"""
        <div class="qros-link-card">
          <div>{body}</div>
          <div class="qros-card-detail">{escape(detail_text)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def news_card(
    title: str, source: str, url: str | None, published_at: Any, summary: str | None
) -> None:
    safe_title = escape(title)
    headline = f'<a href="{escape(url)}" target="_blank">{safe_title}</a>' if url else safe_title
    st.markdown(
        f"""
        <div class="qros-news-card">
          <div>{headline}</div>
          <div class="qros-card-detail">{escape(source)} · {format_date(published_at)}</div>
          <div class="qros-card-detail">{escape(summary or "No summary available.")}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_ticker_info_panel(ticker: str) -> None:
    """Compact info panel shown when a user clicks a ticker row. Fetches data lazily."""
    from qros.dashboard import data  # avoid top-level circular import

    with st.spinner(f"Loading {ticker}…"):
        info = data.ticker_quick_info(ticker)
    direction = (
        "qros-positive"
        if info.get("daily_return") is not None and info["daily_return"] >= 0  # type: ignore[operator]
        else "qros-negative"
    )
    st.markdown(
        f'<div class="qros-card"><div class="qros-card-title">{info["ticker"]}</div>'
        f'<div class="qros-card-value">{format_currency(info["last_price"])}</div>'
        f'<div class="{direction}">{format_percent(info["daily_return"])} today</div></div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(3)
    with cols[0]:
        metric_card("21-day vol", format_percent(info.get("vol_21")))
    with cols[1]:
        metric_card("Next forecast", format_currency(info.get("next_forecast")))
    with cols[2]:
        expected = (
            info["next_forecast"] / info["last_price"] - 1  # type: ignore[operator]
            if info.get("next_forecast") and info.get("last_price")
            else None
        )
        metric_card("Expected move", format_percent(expected))
    if info.get("top_headline"):
        st.caption(f"Latest headline: {info['top_headline']}")


def filing_table(frame: pd.DataFrame) -> None:
    if frame.empty:
        st.info("No SEC filings stored for this ticker yet.")
        return
    view = frame.copy()
    if "filing_url" in view.columns:
        view["Open Link"] = view["filing_url"]
    columns = [
        col
        for col in ["filing_type", "filing_date", "accession_number", "Open Link"]
        if col in view
    ]
    st.dataframe(view[columns].head(12), width="stretch", hide_index=True)
