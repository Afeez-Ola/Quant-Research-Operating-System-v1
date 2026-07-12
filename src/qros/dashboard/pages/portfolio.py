from __future__ import annotations

import plotly.express as px
import streamlit as st

from qros.broker.models import Position
from qros.broker.service import trading212_ticker_to_symbol
from qros.dashboard import data
from qros.dashboard.broker_ui import render_trading212_holdings
from qros.dashboard.components import (
    format_currency,
    format_percent,
    metric_card,
    render_ticker_info_panel,
    section_header,
)
from qros.forecasting.sentiment_chart import score_news_sentiment
from qros.forecasting.service import run_forecast_for_ticker
from qros.macro.regime import MacroRiskRegime
from qros.portfolio.backtest import apply_static_weights
from qros.portfolio.optimization import (
    equal_weight_portfolio,
    maximum_sharpe_portfolio,
    minimum_variance_portfolio,
)
from qros.portfolio.risk import max_drawdown, portfolio_volatility, sharpe_ratio

_STOCK_UNIVERSE: dict[str, list[str]] = {
    "Technology": [
        "AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMZN", "TSLA", "AMD", "AVGO", "QCOM",
        "CRM", "ORCL", "ADBE", "NFLX", "SHOP", "SNOW", "PLTR", "UBER", "NET", "CRWD",
        "MU", "AMAT", "LRCX", "INTC", "ARM",
    ],
    "Finance": [
        "JPM", "BAC", "GS", "MS", "WFC", "V", "MA", "AXP", "C", "BLK",
        "SCHW", "COF", "USB", "PNC", "BRK-B",
    ],
    "Healthcare": [
        "JNJ", "UNH", "PFE", "LLY", "ABBV", "MRK", "BMY", "CVS",
        "ABT", "TMO", "DHR", "ISRG", "AMGN", "GILD",
    ],
    "Energy": [
        "XOM", "CVX", "SLB", "OXY", "VST", "NEE", "DUK", "COP", "EOG", "MPC", "PSX",
    ],
    "Consumer": [
        "WMT", "COST", "HD", "NKE", "MCD", "SBUX", "TGT", "LOW", "LULU", "CMG", "YUM",
    ],
    "Industrial": [
        "CAT", "DE", "BA", "HON", "GE", "RTX", "LMT", "NOC", "UPS", "FDX", "CSX",
    ],
    "ETFs": [
        "SPY", "QQQ", "IWM", "DIA", "VTI", "GLD", "TLT", "XLK", "XLF", "XLE", "ARKK",
    ],
    "International": [
        "TSM", "ASML", "BABA", "SAP", "TM", "SONY", "HSBC", "NVO", "LVMH",
    ],
}


def render(default_tickers: list[str]) -> None:
    section_header("Portfolio Desk", "Live holdings, allocation diagnostics, and private action suggestions.")
    render_trading212_holdings()
    st.divider()
    tickers = data.available_tickers()
    selected = st.multiselect("Optimization universe", tickers, default=default_tickers)
    extras = st.text_input("Add instruments", placeholder="Example: JPM, TSLA, META")
    if extras:
        selected = sorted(
            set(selected)
            | {data.normalize_ticker(ticker) for ticker in extras.split(",") if ticker.strip()}
        )
    if st.button("Backfill missing history", key="portfolio_fetch"):
        rows = 0
        for ticker in selected:
            if data.price_history_frame(ticker).empty:
                rows += data.fetch_free_price_history(ticker)
        st.success(f"Saved {rows:,} new rows.")
    method = st.selectbox(
        "Optimization method", ["Equal weight", "Minimum variance", "Maximum Sharpe"]
    )
    risk_free = st.number_input("Risk-free rate", value=0.0, step=0.005, format="%.4f")
    prices = data.tracked_price_matrix(selected)
    returns = prices.pct_change().dropna(how="all")
    if not selected or returns.empty:
        st.info("Select assets with price history to build a portfolio.")
        return
    if method == "Minimum variance":
        weights = minimum_variance_portfolio(returns)
    elif method == "Maximum Sharpe":
        weights = maximum_sharpe_portfolio(returns, risk_free)
    else:
        weights = equal_weight_portfolio(selected)
    portfolio_returns = apply_static_weights(returns, weights)
    expected = float(portfolio_returns.mean() * 252)
    volatility = portfolio_volatility(
        weights.reindex(returns.columns).fillna(0).to_numpy(), returns.cov() * 252
    )
    sharpe = sharpe_ratio(
        weights.reindex(returns.columns).fillna(0).to_numpy(),
        returns.mean() * 252,
        returns.cov() * 252,
        risk_free,
    )
    cols = st.columns(4)
    with cols[0]:
        metric_card("Expected Return", format_percent(expected))
    with cols[1]:
        metric_card("Volatility", format_percent(volatility))
    with cols[2]:
        metric_card("Sharpe", f"{sharpe:.2f}")
    with cols[3]:
        metric_card("Max Drawdown", format_percent(max_drawdown(portfolio_returns)))
    allocation = weights.rename("weight").reset_index().rename(columns={"index": "ticker"})
    chart_col, perf_col = st.columns(2)
    with chart_col:
        st.plotly_chart(
            px.pie(allocation, names="ticker", values="weight", title="Allocation"), width="stretch"
        )
    with perf_col:
        performance = (1 + portfolio_returns).cumprod().rename("portfolio")
        st.plotly_chart(
            px.line(performance, title="Historical Portfolio Performance"), width="stretch"
        )
    st.divider()
    section_header(
        "Private Portfolio Signals",
        "Local chart, live-news sentiment, quote freshness, and macro regime adjustments.",
    )
    prediction_horizon = st.selectbox(
        "Prediction horizon", [7, 14, 30, 60], index=2, key="portfolio_prediction_horizon"
    )
    if st.button("Run private predictions", key="portfolio_private_predictions"):
        prediction_rows = []
        with st.spinner("Running private sentiment/chart forecasts..."):
            for ticker in selected:
                history = data.price_history_frame(ticker)
                try:
                    forecast = run_forecast_for_ticker(
                        ticker,
                        model_name="sentiment_chart",
                        horizon=int(prediction_horizon),
                    )
                except Exception as exc:
                    prediction_rows.append(
                        {
                            "ticker": ticker,
                            "expected_move": None,
                            "final_forecast": None,
                            "status": f"failed: {exc}",
                        }
                    )
                    continue
                if history.empty:
                    history = data.price_history_frame(ticker)
                last_price = float(history["adjusted_close"].iloc[-1]) if not history.empty else None
                final = float(forecast["predicted_value"].iloc[-1])
                prediction_rows.append(
                    {
                        "ticker": ticker,
                        "expected_move": final / last_price - 1 if last_price else None,
                        "final_forecast": final,
                        "status": "ok",
                    }
                )
        st.dataframe(prediction_rows, width="stretch", hide_index=True)

    st.divider()
    section_header(
        "QROS AI Stock Recommendations",
        "Experimental local research signals for holdings and new stock ideas. Not investment advice.",
    )
    st.caption(
        "Uses local chart forecasts, volatility, live Yahoo Finance headlines, Trading 212 position "
        "P/L, and VIX macro regime when available. No automatic trading is enabled."
    )
    holdings_for_research = sorted(set(selected) | set(_trading212_holding_symbols()))

    # — Sector-based candidate universe ——————————————————————————————————————
    all_sectors = list(_STOCK_UNIVERSE.keys())
    chosen_sectors = st.multiselect(
        "Stock universe (sectors to scan for new ideas)",
        options=all_sectors,
        default=["Technology", "Finance", "ETFs"],
        help="Candidates are drawn from these sectors. Add extras below.",
    )
    universe_from_sectors: list[str] = []
    for sector in chosen_sectors:
        universe_from_sectors.extend(_STOCK_UNIVERSE.get(sector, []))
    extra_text = st.text_input(
        "Add custom tickers",
        placeholder="e.g. RDDT, COIN, MSTR",
        help="Any Yahoo Finance ticker — appended to the sector universe.",
    )
    if extra_text:
        for t in extra_text.split(","):
            s = data.normalize_ticker(t)
            if s and s not in universe_from_sectors:
                universe_from_sectors.append(s)
    candidate_symbols = [t for t in dict.fromkeys(universe_from_sectors)]  # dedupe, preserve order
    st.caption(f"Universe: {len(candidate_symbols)} tickers across {len(chosen_sectors)} sectors")

    if st.button("Generate AI recommendations", key="portfolio_ai_recommendations"):
        with st.spinner("Scoring holdings and candidate ideas…"):
            regime = data.macro_risk_regime()
            holding_rows = [
                _recommendation_row(ticker, int(prediction_horizon), _position_for_symbol(ticker), regime)
                for ticker in holdings_for_research
            ]
            held = set(holdings_for_research)
            idea_rows = [
                _recommendation_row(ticker, int(prediction_horizon), None, regime)
                for ticker in candidate_symbols
                if ticker not in held
            ]
        ranked_ideas = sorted(
            idea_rows,
            key=lambda row: row.get("expected_move") if row.get("expected_move") not in (None, "N/A") else "-999",
            reverse=True,
        )
        st.session_state["_rec_regime"] = regime
        st.session_state["_rec_holdings"] = holding_rows
        st.session_state["_rec_ideas"] = ranked_ideas[:8]

    # — Persistent display (survives row-click reruns) ————————————————————
    if "_rec_holdings" in st.session_state:
        _render_regime_banner(st.session_state["_rec_regime"])

        if st.session_state["_rec_holdings"]:
            st.subheader("Portfolio position actions")
            h_event = st.dataframe(
                st.session_state["_rec_holdings"],
                width="stretch",
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="holding_table",
            )
            if h_event.selection.rows:
                selected_ticker = st.session_state["_rec_holdings"][h_event.selection.rows[0]]["ticker"]
                with st.container(border=True):
                    render_ticker_info_panel(selected_ticker)
        else:
            st.info("No holdings selected or loaded. Refresh Trading 212 holdings or select assets above.")

        if st.session_state["_rec_ideas"]:
            st.subheader("Suggested new stock ideas")
            i_event = st.dataframe(
                st.session_state["_rec_ideas"],
                width="stretch",
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="ideas_table",
            )
            if i_event.selection.rows:
                selected_ticker = st.session_state["_rec_ideas"][i_event.selection.rows[0]]["ticker"]
                with st.container(border=True):
                    render_ticker_info_panel(selected_ticker)
    with st.expander("Methodology notes"):
        st.markdown(
            "QROS v1 uses long-only weights constrained between 0 and 1. Minimum variance minimizes "
            "annualized covariance risk. Maximum Sharpe maximizes expected excess return per unit of "
            "annualized volatility using historical mean returns. Private predictions use a local "
            "heuristic over recent chart momentum, volatility, RSI, and sourced Yahoo Finance headlines. "
            "Recommendations are research prompts, not buy/sell instructions."
        )


def _recommendation_row(
    ticker: str,
    horizon: int,
    position: Position | None,
    regime: MacroRiskRegime,
) -> dict[str, object]:
    try:
        history = data.price_history_frame(ticker)
        forecast = run_forecast_for_ticker(ticker, model_name="sentiment_chart", horizon=horizon)
        last_price = float(history["adjusted_close"].iloc[-1]) if not history.empty else None
        final_forecast = float(forecast["predicted_value"].iloc[-1])
        expected_move = final_forecast / last_price - 1 if last_price else None
        news_items = data.latest_market_news(ticker, limit=5)
        sentiment = score_news_sentiment(news_items)
        pnl_pct = _position_pnl_pct(position)
        signal = _signal_strength(expected_move, sentiment)
        action = _action_label(expected_move, sentiment, pnl_pct, position is not None, regime.recommendation_bias)
        return {
            "ticker": ticker,
            "action": action,
            "risk_adjusted_action": _risk_adjusted_action(action, regime),
            "macro_regime": regime.name,
            "suggested_weight_multiplier": f"{regime.exposure_multiplier * signal:.0%}",
            "expected_move": format_percent(expected_move),
            "sentiment": f"{sentiment:+.2f}",
            "signal_strength": f"{signal:.0%}",
            "sizing_note": _sizing_note(signal, regime),
            "quote_freshness": _quote_freshness_note(ticker),
            "last_price": format_currency(last_price),
            "forecast": format_currency(final_forecast),
            "position_value": format_currency(position.market_value) if position else "N/A",
            "pnl": format_currency(position.unrealized_pnl) if position else "N/A",
            "thesis": _thesis(ticker, expected_move, sentiment, pnl_pct, news_items, regime),
        }
    except Exception as exc:
        return {
            "ticker": ticker,
            "action": "Needs data",
            "risk_adjusted_action": "Needs data",
            "macro_regime": regime.name,
            "suggested_weight_multiplier": "N/A",
            "expected_move": "N/A",
            "sentiment": "N/A",
            "signal_strength": "N/A",
            "sizing_note": "N/A",
            "quote_freshness": _quote_freshness_note(ticker),
            "last_price": "N/A",
            "forecast": "N/A",
            "position_value": format_currency(position.market_value) if position else "N/A",
            "pnl": format_currency(position.unrealized_pnl) if position else "N/A",
            "thesis": f"Could not score this ticker yet: {exc}",
        }


def _action_label(
    expected_move: float | None,
    sentiment: float,
    pnl_pct: float | None,
    is_holding: bool,
    regime_bias: int = 0,
) -> str:
    if expected_move is None:
        return "Needs data"
    if is_holding and pnl_pct is not None and pnl_pct > 0.20 and expected_move < 0.03:
        return "Take partial profit"
    if is_holding and expected_move <= -0.05:
        return "Reduce / take profit"
    # In stress/risk-off regimes cap aggressive buy signals
    buy_threshold = 0.08 if regime_bias >= 1 else 0.10
    if expected_move >= buy_threshold and sentiment >= 0 and regime_bias >= 0:
        return "Buy / add"
    if expected_move >= buy_threshold and regime_bias < 0:
        return "Hold / accumulate"  # downgrade — macro headwind overrides chart signal
    if expected_move >= 0.04:
        return "Hold / accumulate"
    if expected_move <= -0.04:
        return "Avoid / trim"
    return "Hold / watch"


def _risk_adjusted_action(action: str, regime: MacroRiskRegime) -> str:
    if regime.recommendation_bias >= 1:
        return action
    if regime.recommendation_bias == 0:
        return action.replace("Buy / add", "Buy selectively")
    if regime.recommendation_bias == -1:
        mapping = {
            "Buy / add": "Hold / wait for volatility to cool",
            "Hold / accumulate": "Hold / small adds only",
            "Hold / watch": "Hold / watch risk",
            "Take partial profit": "Take partial profit",
            "Reduce / take profit": "Reduce / take profit",
            "Avoid / trim": "Avoid / trim",
        }
        return mapping.get(action, action)
    mapping = {
        "Buy / add": "Avoid new buys in stress",
        "Hold / accumulate": "Hold only / no adds",
        "Hold / watch": "Hold / protect downside",
        "Take partial profit": "Take profit / raise cash",
        "Reduce / take profit": "Reduce / raise cash",
        "Avoid / trim": "Avoid / trim",
    }
    return mapping.get(action, action)


def _signal_strength(expected_move: float | None, sentiment: float) -> float:
    """Combine expected_move and sentiment into a 0–1 conviction score."""
    move_score = max(0.0, min(1.0, (expected_move + 0.20) / 0.40)) if expected_move is not None else 0.5
    sent_score = max(0.0, min(1.0, (sentiment + 1.0) / 2.0))
    return 0.70 * move_score + 0.30 * sent_score


def _sizing_note(signal: float, regime: MacroRiskRegime) -> str:
    """Suggested relative position size: base_weight × exposure_multiplier × signal_strength."""
    combined = regime.exposure_multiplier * signal
    return f"{combined:.0%} of base weight (×{regime.exposure_multiplier:.0%} macro, ×{signal:.0%} signal)"


def _quote_freshness_note(ticker: str) -> str:
    freshness = data.quote_freshness(ticker)
    source = freshness.get("source")
    quote_date = freshness.get("quote_date") or "unknown date"
    status = freshness.get("status")
    if freshness.get("used_alpha_vantage"):
        return f"Alpha Vantage fallback ({quote_date})"
    if status == "fresh":
        return f"Fresh local/Yahoo ({quote_date})"
    return f"{source} {status}"


def _thesis(
    ticker: str,
    expected_move: float | None,
    sentiment: float,
    pnl_pct: float | None,
    news_items: list[object],
    regime: MacroRiskRegime,
) -> str:
    move = format_percent(expected_move) if expected_move is not None else "N/A"
    pnl = format_percent(pnl_pct) if pnl_pct is not None else "N/A"
    tone = "positive" if sentiment > 0.15 else "negative" if sentiment < -0.15 else "mixed"
    headline = getattr(news_items[0], "title", "No recent headline") if news_items else "No recent headline"
    return (
        f"{ticker}: {move} private forecast, {tone} news (score {sentiment:+.2f}), P/L {pnl}. "
        f"Macro: {regime.name} (VIX {regime.vix or 'N/A'}). Key headline: {headline}"
    )


def _render_regime_banner(regime: MacroRiskRegime) -> None:
    colours = {
        "Risk-on / calm": "🟢",
        "Neutral / normal": "🟡",
        "Risk-off / elevated": "🟠",
        "Stress / crisis": "🔴",
        "Unknown": "⚪",
    }
    icon = colours.get(regime.name, "⚪")
    cols = st.columns(4)
    with cols[0]:
        metric_card("Macro regime", f"{icon} {regime.name}")
    with cols[1]:
        metric_card("VIX", f"{regime.vix:.1f}" if regime.vix is not None else "N/A")
    with cols[2]:
        metric_card("Exposure multiplier", format_percent(regime.exposure_multiplier))
    with cols[3]:
        metric_card("Band multiplier", f"{regime.forecast_band_multiplier:.2f}×")
    st.caption(f"Macro signal: {regime.description}")


def _position_pnl_pct(position: Position | None) -> float | None:
    if position is None or position.market_value in (None, 0) or position.unrealized_pnl is None:
        return None
    cost_basis = position.market_value - position.unrealized_pnl
    if cost_basis == 0:
        return None
    return position.unrealized_pnl / cost_basis


def _trading212_holding_symbols() -> list[str]:
    return [trading212_ticker_to_symbol(position.symbol) for position in _trading212_positions()]


def _position_for_symbol(symbol: str) -> Position | None:
    for position in _trading212_positions():
        if trading212_ticker_to_symbol(position.symbol) == symbol:
            return position
    return None


def _trading212_positions() -> list[Position]:
    snapshot = st.session_state.get("t212_snapshot") or {}
    positions = snapshot.get("positions") if isinstance(snapshot, dict) else None
    return [position for position in positions or [] if isinstance(position, Position)]


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    context = bootstrap_page("Portfolio")
    render(context.default_portfolio)
