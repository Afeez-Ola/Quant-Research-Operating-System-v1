"""Trading 212 holdings and trade-approval UI for the Streamlit dashboard."""

from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import streamlit as st

from qros.agent.models import ResearchIdea
from qros.broker.approval import ApprovalGate, PendingOrder
from qros.broker.base import BrokerError
from qros.broker.factory import (
    create_trading212_adapter,
    load_trading212_environment,
    trading212_credentials_configured,
)
from qros.broker.models import AccountSummary, Instrument, OrderKind, Position
from qros.broker.service import trading212_ticker_to_symbol
from qros.dashboard.components import format_currency, format_number, format_percent, section_header
from qros.dashboard.journal import load_open_research_ideas

_SESSION_GATE_KEY = "qros_approval_gate"


def render_trading212_holdings() -> None:
    """Show live Trading 212 account summary and open positions."""

    section_header(
        "Trading 212 Live Holdings",
        "Pull account summary and open positions from your configured Trading 212 API keys.",
    )
    if not trading212_credentials_configured():
        st.info(
            "Trading 212 is not configured. Set `TRADING212_API_KEY` and "
            "`TRADING212_API_SECRET` in your environment, then refresh."
        )
        return

    env = load_trading212_environment().value
    st.caption(f"Environment: {env}")

    if st.button("Refresh Trading 212 holdings", key="t212_refresh_holdings"):
        _load_trading212_snapshot()

    snapshot = st.session_state.get("t212_snapshot")
    if snapshot is None:
        st.info("Click refresh to load your Trading 212 account and positions.")
        return
    if snapshot.get("error"):
        st.error(snapshot["error"])
        return
    if snapshot.get("warning"):
        st.warning(snapshot["warning"])

    account = snapshot["account"]
    positions: list[Position] = snapshot["positions"]
    metric_cols = st.columns(4)
    with metric_cols[0]:
        st.metric("Cash Available", format_currency(account.cash))
    with metric_cols[1]:
        st.metric("Total Value", format_currency(account.equity))
    with metric_cols[2]:
        st.metric("Open Positions", str(len(positions)))
    with metric_cols[3]:
        currency = account.currency or "N/A"
        st.metric("Currency", currency)

    if not positions:
        st.success("No open Trading 212 positions.")
        return

    rows = []
    for position in positions:
        rows.append(
            {
                "ticker": position.symbol,
                "yahoo_symbol": trading212_ticker_to_symbol(position.symbol),
                "quantity": position.quantity,
                "market_value": position.market_value,
                "average_price": position.average_price,
                "unrealized_pnl": position.unrealized_pnl,
            }
        )
    frame = pd.DataFrame(rows)
    st.dataframe(
        frame,
        column_config={
            "ticker": "T212 Ticker",
            "yahoo_symbol": "Yahoo Symbol",
            "quantity": st.column_config.NumberColumn(format="%.4f"),
            "market_value": st.column_config.NumberColumn(format="zł %.2f"),
            "average_price": st.column_config.NumberColumn(format="zł %.2f"),
            "unrealized_pnl": st.column_config.NumberColumn(format="zł %.2f"),
        },
        hide_index=True,
        width="stretch",
    )
    allocation = frame.dropna(subset=["market_value"])
    if not allocation.empty and allocation["market_value"].sum() > 0:
        st.plotly_chart(
            px.pie(
                allocation,
                names="ticker",
                values="market_value",
                title="Trading 212 Allocation by Market Value",
            ),
            width="stretch",
        )


def render_trade_approval(*, ticker: str) -> None:
    """Review agent ideas and approve or reject broker orders."""

    section_header(
        "Trade Approval",
        "Research ideas become pending orders first. Only explicit approval sends orders to Trading 212.",
    )
    if not trading212_credentials_configured():
        st.warning(
            "Configure Trading 212 credentials to queue and execute orders. "
            "Journal ideas can still be reviewed below."
        )

    gate = _get_approval_gate()
    ideas = load_open_research_ideas(symbol=ticker, limit=10)
    all_ideas = load_open_research_ideas(limit=10)

    tab_current, tab_all, tab_pending = st.tabs(
        [f"{ticker} Ideas", "All Open Ideas", "Pending Orders"]
    )

    with tab_current:
        _render_idea_queue(gate, ideas, key_prefix=f"idea_{ticker}")

    with tab_all:
        _render_idea_queue(gate, all_ideas, key_prefix="idea_all")

    with tab_pending:
        _render_pending_orders(gate)


def _render_idea_queue(
    gate: ApprovalGate | None,
    ideas: list[tuple[int, ResearchIdea]],
    *,
    key_prefix: str,
) -> None:
    if not ideas:
        st.info("No open research ideas available for trade approval.")
        return

    for journal_id, idea in ideas:
        st.markdown(
            f"""
            <div class="qros-card">
              <div class="qros-kicker">{idea.action.value.upper()} · {idea.symbol}</div>
              <div class="qros-title">{idea.thesis}</div>
              <div class="qros-subtitle">
                Confidence {format_percent(idea.confidence, decimals=0)} ·
                R/R {idea.reward_risk_ratio:.2f} · Journal #{journal_id}
              </div>
              <div class="qros-card-detail">{idea.rationale}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        cols = st.columns([2, 2, 1, 1])
        with cols[0]:
            order_symbol = st.text_input(
                "Trading 212 ticker",
                value=_default_trading212_ticker(idea.symbol),
                key=f"{key_prefix}_symbol_{journal_id}",
                help="Use the Trading 212 instrument ticker, e.g. AAPL_US_EQ.",
            )
        with cols[1]:
            quantity = st.number_input(
                "Quantity",
                min_value=0.0001,
                value=1.0,
                step=0.1,
                format="%.4f",
                key=f"{key_prefix}_qty_{journal_id}",
            )
        with cols[2]:
            order_kind = st.selectbox(
                "Order type",
                ["Market", "Limit"],
                key=f"{key_prefix}_kind_{journal_id}",
            )
        with cols[3]:
            limit_price = None
            if order_kind == "Limit":
                limit_price = st.number_input(
                    "Limit price",
                    min_value=0.01,
                    value=float(idea.entry_price or 1.0),
                    step=0.01,
                    key=f"{key_prefix}_limit_{journal_id}",
                )
        if st.button("Queue for approval", key=f"{key_prefix}_queue_{journal_id}"):
            if gate is None:
                st.error("Trading 212 is not configured.")
            else:
                try:
                    queued_idea = idea.model_copy(update={"symbol": order_symbol.strip().upper()})
                    pending = gate.submit_idea(
                        queued_idea,
                        quantity=float(quantity),
                        kind=OrderKind.LIMIT if order_kind == "Limit" else OrderKind.MARKET,
                        limit_price=float(limit_price) if limit_price is not None else None,
                    )
                    st.success(f"Queued pending order {pending.id[:8]} for {queued_idea.symbol}.")
                except (ValueError, BrokerError) as exc:
                    st.error(str(exc))


def _render_pending_orders(gate: ApprovalGate | None) -> None:
    if gate is None:
        st.info("Configure Trading 212 credentials to manage pending broker orders.")
        return

    pending = gate.list_pending()
    recent = gate.list_processed()
    if not pending and not recent:
        st.info("No pending or recently processed orders in this session.")
        return

    if pending:
        st.markdown("**Awaiting approval**")
        for order in pending:
            _render_pending_card(gate, order, actionable=True)
    if recent:
        st.markdown("**Recently processed this session**")
        for order in recent:
            _render_pending_card(gate, order, actionable=False)


def _render_pending_card(gate: ApprovalGate, pending: PendingOrder, *, actionable: bool) -> None:
    idea = pending.idea
    order = pending.order
    st.markdown(
        f"""
        <div class="qros-card">
          <div class="qros-kicker">{pending.status.value.upper()} · {order.side.value.upper()}</div>
          <div class="qros-title">{order.symbol} × {format_number(order.quantity, decimals=4)}</div>
          <div class="qros-subtitle">
            {order.kind.value.title()} order · Confidence {format_percent(idea.confidence, decimals=0)}
          </div>
          <div class="qros-card-detail">{idea.thesis}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if actionable:
        approve_col, reject_col = st.columns(2)
        with approve_col:
            if st.button("Approve & send", key=f"approve_{pending.id}"):
                try:
                    result = gate.approve(pending.id)
                    st.success(
                        f"Order submitted: {result.status} "
                        f"(filled {format_number(result.filled_quantity, decimals=4)})"
                    )
                    st.rerun()
                except (ValueError, BrokerError) as exc:
                    st.error(str(exc))
        with reject_col:
            if st.button("Reject", key=f"reject_{pending.id}"):
                try:
                    gate.reject(pending.id)
                    st.warning("Order rejected.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    elif pending.result is not None:
        result = pending.result
        st.caption(
            f"Broker status: {result.status} · "
            f"Filled {format_number(result.filled_quantity, decimals=4)} · "
            f"Avg {format_currency(result.average_price)}"
        )


def _get_approval_gate() -> ApprovalGate | None:
    if not trading212_credentials_configured():
        return None
    if _SESSION_GATE_KEY not in st.session_state:
        try:
            broker = create_trading212_adapter()
            st.session_state[_SESSION_GATE_KEY] = ApprovalGate(broker)
        except BrokerError:
            return None
    return st.session_state[_SESSION_GATE_KEY]


def _load_trading212_snapshot() -> None:
    try:
        adapter = create_trading212_adapter()
        warning = None
        try:
            account = adapter.get_account()
        except BrokerError as exc:
            account = AccountSummary()
            warning = (
                "Trading 212 positions loaded, but account summary was blocked. "
                f"Check Account Data permission/IP restrictions if you want cash/equity. ({exc})"
            )
        positions = adapter.list_positions()
        st.session_state["t212_snapshot"] = {
            "account": account,
            "positions": positions,
            "warning": warning,
        }
    except BrokerError as exc:
        st.session_state["t212_snapshot"] = {"error": str(exc)}


def _default_trading212_ticker(symbol: str) -> str:
    normalized = symbol.strip().upper()
    instruments: list[Instrument] | None = st.session_state.get("t212_instruments")
    if instruments is None and trading212_credentials_configured():
        try:
            instruments = create_trading212_adapter().list_instruments()
            st.session_state["t212_instruments"] = instruments
        except BrokerError:
            instruments = []
    if instruments:
        for instrument in instruments:
            if instrument.symbol.upper() == normalized:
                return instrument.symbol
            if instrument.symbol.upper().startswith(f"{normalized}_"):
                return instrument.symbol
    if "_" not in normalized:
        return f"{normalized}_US_EQ"
    return normalized


def agent_available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY")) and os.getenv("QROS_OFFLINE") != "1"
