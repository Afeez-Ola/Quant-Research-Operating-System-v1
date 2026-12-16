# QROS Financial Intelligence MCP

Install the optional component with `python -m pip install -e '.[mcp]'`.
Configure your MCP client to launch the installed `qros-mcp` executable over
stdio. Use the executable's absolute path if the client starts outside your
virtual environment.

The local tools cover portfolio weights, historical VaR and Expected Shortfall
using QROS risk metrics, simplified discounted expected credit loss, and
compounded market, sector, and symbol shocks. Supply amounts in a common currency
and returns at a common observation frequency as decimal fractions. ECL inputs
are caller estimates and the tool does not determine IFRS 9 staging.

Market history, financial statements, and company news use Monid. Company
research returns publisher metadata and article links where available. To
enable paid execution for an authorized MCP client, supply `QROS_MONID_API_KEY`
through its secret environment, set `QROS_MONID_ALLOW_PAID_CALLS=true`, and
configure `QROS_MONID_MAX_COST_USD` as a positive per-request estimate ceiling.
`QROS_OFFLINE=1` overrides paid enablement. Keep a separate workspace spend
limit for cumulative or usage-based charges.

Catalog prices observed on 2026-12-16 were $0.0006 per DefiLlama history or
statements request and $0.002 per Context.dev credit (up to 10 returned articles
per credit). Verify current pricing before enabling paid execution.

Run `QROS_OFFLINE=1 pytest -q tests/test_mcp_stdio.py` for the subprocess
protocol test. It uses a dummy credential and an in-process HTTP fixture for
all provider responses.
