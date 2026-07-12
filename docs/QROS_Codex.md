# QROS Codex Architecture Spec

This document merges the Codex playbook, repo rules, and the current QROS v1
prototype into a fresh architecture target. The rebuild should be incremental:
preserve the working Streamlit app while adding production-grade modules.

## Target Architecture

- `src/qros/warehouse`: SQLAlchemy models for symbols, OHLCV candles,
  fundamentals, macro indicators, features, research journal, model versions,
  and portfolio holdings.
- `src/qros/data`: ingestion and validation for daily OHLCV and macro series.
- `src/qros/risk`: parametric and historical VaR, Expected Shortfall, stress
  tests, and portfolio risk diagnostics.
- `src/qros/portfolio`: mean-variance and later risk-parity optimization.
- `src/qros/forecast`: XGBoost baseline, GARCH volatility, and future TFT hooks.
- `src/qros/agent`: OpenAI Responses API research agent with structured outputs.
- `src/qros/api`: FastAPI service exposing portfolio, research, forecast, data,
  and admin endpoints.
- `frontend/`: React + Tailwind dashboard target.

## Warehouse Entities

- `Symbol`
- `OhlcvCandle`
- `Fundamental`
- `MacroIndicator`
- `Feature`
- `ResearchJournalEntry`
- `ModelVersion`
- `PortfolioHolding`

Cash, PnL, and portfolio market values use decimal storage. Model features and
returns may use floats for numerical computation.

## Build Sequence

1. Warehouse models and tests.
2. Data validators and ingestion contracts.
3. Portfolio and risk foundations.
4. Research agent skeleton with mocked OpenAI tests.
5. Forecasting baseline interfaces.
6. FastAPI backend.
7. React frontend.
8. Learning loop and calibration reports.

## Offline Testing

Tests must not depend on live APIs by default. Mark live tests with
`@pytest.mark.live` and skip them when `QROS_OFFLINE=1`.
