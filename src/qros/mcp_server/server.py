"""FastMCP entry point for QROS Financial Intelligence."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from .analytics import expected_credit_loss, historical_var, portfolio_summary, stress_test
from .monid import MonidClient
from .research import normalize_research

mcp = FastMCP("QROS Financial Intelligence")

mcp.tool(portfolio_summary)
mcp.tool(historical_var)
mcp.tool(expected_credit_loss)
mcp.tool(stress_test)


@mcp.tool
def get_market_history(ticker: str, country: str = "US", timeframe: str = "1Y") -> Any:
    """Fetch equity price history from Monid/DefiLlama (paid, policy-gated)."""
    return MonidClient().price_history(ticker, country, timeframe)


@mcp.tool
def get_financial_statements(ticker: str, country: str = "US") -> Any:
    """Fetch annual and quarterly statements from Monid/DefiLlama (paid, policy-gated)."""
    return MonidClient().statements(ticker, country)


@mcp.tool
def research_company(ticker: str, limit: int = 10) -> dict[str, Any]:
    """Return source-backed company news from Monid/Context.dev (paid, policy-gated)."""
    return normalize_research(ticker, MonidClient().company_news(ticker, limit))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
