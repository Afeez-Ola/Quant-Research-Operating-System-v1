"""Broker-facing helpers for CLI and dashboard surfaces."""

from __future__ import annotations

from qros.broker.models import AccountSummary, Position


def trading212_ticker_to_symbol(ticker: str) -> str:
    """Best-effort map a Trading 212 ticker (e.g. ``AAPL_US_EQ``) to a Yahoo symbol."""

    if "_US_EQ" in ticker:
        return ticker.split("_", maxsplit=1)[0]
    return ticker


def format_account_summary(account: AccountSummary) -> str:
    """Render an account snapshot for CLI output."""

    lines = [
        f"Account ID: {account.account_id or 'N/A'}",
        f"Currency: {account.currency or 'N/A'}",
        f"Cash (available): {account.cash if account.cash is not None else 'N/A'}",
        f"Total value: {account.equity if account.equity is not None else 'N/A'}",
    ]
    raw = account.raw or {}
    investments = raw.get("investments") or {}
    if investments:
        unrealized = investments.get("unrealizedProfitLoss")
        realized = investments.get("realizedProfitLoss")
        if unrealized is not None:
            lines.append(f"Unrealized P&L: {unrealized}")
        if realized is not None:
            lines.append(f"Realized P&L: {realized}")
    return "\n".join(lines)


def format_positions(positions: list[Position]) -> str:
    """Render open positions for CLI output."""

    if not positions:
        return "No open positions."
    lines = ["Symbol | Qty | Market Value | Avg Price | Unrealized P&L", "-" * 56]
    for position in positions:
        lines.append(
            " | ".join(
                [
                    position.symbol,
                    f"{position.quantity:g}",
                    _format_optional(position.market_value),
                    _format_optional(position.average_price),
                    _format_optional(position.unrealized_pnl),
                ]
            )
        )
    return "\n".join(lines)


def _format_optional(value: float | None) -> str:
    return f"{value:g}" if value is not None else "N/A"
