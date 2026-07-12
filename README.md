# Quant Research Operating System - QROS v1

## Project Overview

QROS is a Python quant research platform for collecting market data, storing it locally,
engineering features, forecasting financial time series, evaluating forecasts, generating
research reports, and reviewing results in a Streamlit dashboard.

This project is for research and education only. It is not investment advice. Forecasts are
experimental, financial markets are noisy, and every model output should be evaluated before it
is trusted.

## Why This Matters

QROS demonstrates the workflow expected in a quant analyst, portfolio analyst, or risk analyst
environment: repeatable data ingestion, feature engineering, model abstraction, benchmark
forecasting, forecast evaluation, portfolio construction, risk metrics, reporting, and DevOps.

## Architecture

- `src/qros/config.py` loads YAML settings and configured asset universes.
- `src/qros/database/` defines SQLAlchemy models and SQLite initialization.
- `src/qros/data_ingestion/` downloads and normalizes free Yahoo Finance data.
- `src/qros/features/` computes returns, volatility, and technical indicators.
- `src/qros/forecasting/` contains a replaceable forecasting interface, naive baselines, a lazy
  TimesFM adapter, evaluation metrics, and forecast orchestration.
- `src/qros/portfolio/` implements risk functions and long-only portfolio optimization.
- `src/qros/research/` generates markdown research reports from database values.
- `src/qros/research/sec_client.py` fetches official SEC EDGAR company submissions.
- `src/qros/research/source_registry.py` stores curated official company and macro sources.
- `src/qros/dashboard/` exposes the redesigned Streamlit dashboard with sidebar navigation.

## Codex Rebuild Track

The repository now also includes the merged Codex playbook for rebuilding QROS into a larger
production architecture:

- `AGENTS.md` contains always-on engineering rules.
- `.codex/config.toml` contains Codex model/sandbox/tooling settings.
- `docs/QROS_Codex.md` contains the architecture target.
- `src/qros/warehouse/` starts the new SQLAlchemy warehouse model layer.
- `src/qros/data/` starts Pydantic ingestion validation contracts.
- `src/qros/risk/` starts standalone risk analytics.
- `frontend/` is reserved for the React + Tailwind dashboard target.

The current Streamlit app remains available while this rebuild proceeds incrementally.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install ".[dev]"
```

Optional TimesFM support:

```bash
python -m pip install ".[timesfm]"
```

Optional OpenAI research-agent support:

```bash
python -m pip install ".[agent]"
```

TimesFM can require a backend such as PyTorch or Flax depending on the version and hardware.
If the local TimesFM runtime cannot initialize, QROS falls back to the naive baseline so the
research workflow still runs.

## Configuration

Default settings live in `config/settings.yaml`, and default assets live in `config/assets.yaml`.
The default database is SQLite at `data/qros.db`. Override it with:

```bash
export QROS_DATABASE_URL=sqlite:///data/qros.db
```

## Ingest Data

Initialize the SQLite database and download the configured Yahoo Finance asset universe:

```bash
qros init-db
qros ingest-prices
```

Then compute returns and volatility features:

```bash
qros compute-features
```

## Run Forecasts

```bash
qros forecast --model naive --horizon 30
```

You can forecast an individual ticker even if it is not yet in SQLite. QROS will first try to
fetch free Yahoo Finance price history, save it locally, and then run the forecast:

```bash
qros forecast --ticker JPM --model naive --horizon 30
```

If TimesFM is installed and can initialize locally:

```bash
qros forecast --model timesfm --horizon 30
```

If TimesFM is unavailable, QROS logs the issue and falls back to the naive forecaster.

Evaluate forecasts once actual values exist in the database:

```bash
qros evaluate-forecasts --model naive
```

## Generate Reports

```bash
qros generate-report
```

Reports are written to `data/reports/daily_report_YYYY-MM-DD.md`. Reports only summarize values
available in the database. If data is missing, the report says so.

## Research Intelligence

QROS includes a ticker-specific Research Intelligence layer for official-source research. It stores
company profiles, official links, recent SEC filings, official research items, and update logs in
SQLite.

Refresh one ticker:

```bash
qros update-research --ticker AAPL
```

Refresh all configured tickers:

```bash
qros update-research --all
```

Show stored research status:

```bash
qros show-research --ticker AAPL
```

The SEC integration uses official SEC endpoints:

- `https://www.sec.gov/files/company_tickers.json`
- `https://data.sec.gov/submissions/CIK##########.json`

The SEC User-Agent is configured in `config/settings.yaml`. QROS focuses on 10-K, 10-Q, 8-K,
DEF 14A, and S-1 filings.

Official source policy:

- Prefer official company, SEC, government, central bank, and regulator sources.
- Do not invent investor relations or document URLs.
- If an official source is unknown, show a missing-source message.
- Cache results locally and deduplicate by URL or SEC accession number.

## TimesFM Integration Notes

TimesFM is Google's open-source pretrained time-series foundation model for forecasting. The
official repository is `google-research/timesfm`, and the current upstream README describes
TimesFM as a Google Research model with PyPI installation options such as `timesfm[torch]` and
`timesfm[flax]`.

QROS v1 uses TimesFM through `TimesFMForecaster`, but the project never depends entirely on
TimesFM. The baseline `NaiveForecaster` remains available for debugging, benchmarking, and
environments where TimesFM cannot be installed or initialized.

QROS v1 forecasts adjusted close prices. Later versions can add return forecasts, volatility
forecasts, quantile calibration, and model comparison reports.

TimesFM forecasts should be evaluated, not blindly trusted. The model is advanced, but financial
markets are noisy, non-stationary, and vulnerable to regime changes.

## Run Dashboard

Run:

```bash
streamlit run src/qros/dashboard/app.py
```

The dashboard includes Dashboard, Markets, Forecasts, Risk, Portfolio, Research Intelligence,
Reports, and Settings pages in the sidebar.
In the Forecasts and Risk tabs, type any supported ticker and click the fetch button to populate
missing local history from the free Yahoo Finance data source. Portfolio also accepts extra
comma-separated tickers and can fetch missing histories for selected assets.
In Research Intelligence, search a ticker such as `AAPL`, click `Update official research`, and
review official links, SEC filings, official news/research items, and a QROS generated summary.

## Trading 212 Broker Integration

QROS includes a Trading 212 Public API adapter in `src/qros/broker/`. It supports account summary,
open positions, instrument lookup, and market/limit order placement through a human approval gate.
Orders are never sent automatically from research ideas.

Configure credentials in `.env` (demo by default):

```bash
TRADING212_API_KEY=your-api-key
TRADING212_API_SECRET=your-api-secret
TRADING212_ENV=demo   # or live
```

Generate keys in the Trading 212 app under Settings → API. Demo keys only work against
`demo.trading212.com`; live keys only work against `live.trading212.com`.

CLI commands:

```bash
qros broker account
qros broker positions
qros broker instruments --limit 20
```

Trading 212 uses signed order quantities: positive for buys, negative for sells. QROS keeps
broker-neutral `OrderIntent` models with explicit sides and translates them inside the adapter.
Use Trading 212 tickers such as `AAPL_US_EQ` when placing orders.

In the Streamlit dashboard:

- **Portfolio** page: refresh live Trading 212 account summary, positions, and allocation chart.
- **Research Intelligence** page: queue agent journal ideas for approval, then approve or reject
  pending orders before they are sent to Trading 212.

## OpenAI Research Agent

QROS also includes an optional two-tier research agent in `src/qros/agent/`. It scans a watchlist
with a cheaper model first, then escalates only high-confidence anomalies to the thesis model. The
agent uses Pydantic schemas as strict structured-output contracts and is fully testable with fake
clients.

The live agent uses the local database first. If a ticker has no local price history, the agent can
fetch free Yahoo Finance history through QROS' existing `yfinance` ingestion layer, save it to
SQLite, and build context from real adjusted-close prices plus the 52-week high/low range. Forecast
values come from stored QROS forecasts when available; otherwise the agent uses the latest real
price as a neutral baseline.

```bash
export OPENAI_API_KEY=...
python -c "from qros.agent.scheduler import run_once; print(run_once(['AAPL', 'MSFT']))"
```

The agent is optional. Normal ingestion, forecasting, reporting, and dashboard flows do not require
`OPENAI_API_KEY`. Set `QROS_OFFLINE=1` to skip live agent runs in local/offline environments. If you
want no live market-data fetches inside custom code, instantiate `WarehouseContextProvider` with
`fetch_if_missing=False`.

Dashboard screenshots placeholder:

- Add screenshots to `docs/screenshots/` after running the app locally.

The CLI starts the dashboard on a stable default port:

```bash
qros run-dashboard --port 8501
```

## Expected First Milestone

The first working local flow is:

```bash
qros init-db
qros ingest-prices
qros compute-features
qros forecast --model naive --horizon 30
qros generate-report
qros run-dashboard
```

Then, if TimesFM is available:

```bash
qros forecast --model timesfm --horizon 30
```

The naive baseline is intentionally part of the milestone. TimesFM is the advanced model, but
QROS must remain useful without it.

## Docker

```bash
docker compose up --build
```

The dashboard will be available at `http://localhost:8501`.

## Development

```bash
make lint
make test
make format
```

CI runs Ruff and pytest on push and pull requests.

## Build Order

QROS v1 was built in this order:

1. Repository structure
2. `pyproject.toml`
3. Config loader
4. Database models
5. Database initialization CLI
6. Yahoo Finance ingestion
7. Returns and volatility features
8. Naive forecaster
9. TimesFM wrapper
10. Forecast service
11. Forecast evaluation
12. Portfolio risk functions
13. Portfolio optimization
14. Report generator
15. Streamlit dashboard
16. Tests
17. Docker
18. README

## Investment Disclaimer

QROS is an educational research system. It is not investment advice. Forecasts and generated
summaries are experimental and should be independently verified.

## Limitations

- Yahoo Finance is a free data source and may have missing, revised, or delayed data.
- SQLite is the v1 storage backend; PostgreSQL can be added behind the SQLAlchemy layer later.
- Forecasts are experimental and should not be used as trading signals without validation.
- Financial time series are noisy, non-stationary, and regime-dependent.
- TimesFM package APIs and backend requirements may change; QROS isolates that risk behind the
  forecasting interface and falls back to the naive baseline.
- SEC, company, and official-source integrations can be delayed, unavailable, or rate-limited.

## Roadmap

- FRED macro data and ECB rates
- SEC filings and news sentiment
- Risk parity, Monte Carlo VaR, and GARCH volatility
- Factor models and a richer backtesting engine
- FastAPI backend and PostgreSQL deployment
- AI research assistant and Telegram daily briefing bot
