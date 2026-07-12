# AGENTS.md - Quant Research Operating System (QROS)

This repository is being rebuilt as QROS: an AI-powered quant research and
portfolio platform. The always-on architecture reference is `docs/QROS_Codex.md`.

## Project Shape

QROS has these main services:

1. `src/qros/data` - market data ingestion and validation.
2. `src/qros/warehouse` - SQLAlchemy warehouse models and persistence.
3. `src/qros/forecast` - forecasting interfaces and model registry.
4. `src/qros/agent` - OpenAI Responses API research agent.
5. `src/qros/portfolio` - portfolio construction and optimization.
6. `src/qros/risk` - VaR, Expected Shortfall, and stress tests.
7. `src/qros/api` - FastAPI backend.
8. `frontend/` - React + Tailwind dashboard target.

The existing Streamlit implementation under `src/qros/dashboard` remains usable
while the new architecture is built incrementally.

## Golden Rules

- Run `pytest -q` after touching Python code.
- Run `ruff check .` before declaring done.
- Never commit secrets. Read credentials from environment variables only.
- Python code must be typed; new API surfaces use Pydantic models.
- Money is never stored as float. Use `Decimal` / SQLAlchemy `Numeric`.
- Live network tests must be marked and skipped when `QROS_OFFLINE=1`.
- Do not hand-edit migrations; generate them with Alembic when migrations exist.
- Keep public functions explainable and covered by tests.

## OpenAI Agent Rules

- Agent code must use the OpenAI API, specifically the Responses API.
- Use strict Structured Outputs with Pydantic models for research ideas.
- `OPENAI_API_KEY` comes from the environment.
- No research recommendation is stored without rationale and confidence.

## Definition Of Done

- `pytest -q` passes.
- `ruff check .` passes.
- New behavior has tests.
- No hardcoded keys or credentials are present.
- Schema changes are reflected in SQLAlchemy models.
- The diff is scoped to the requested task.
