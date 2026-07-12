#!/usr/bin/env bash
set -euo pipefail

PYTHON="${PYTHON:-python3.12}"
VENV_DIR="${VENV_DIR:-.venv}"

echo "==> Creating virtual environment in ${VENV_DIR}"
"${PYTHON}" -m venv "${VENV_DIR}"
source "${VENV_DIR}/bin/activate"

echo "==> Upgrading pip"
python -m pip install --quiet --upgrade pip

echo "==> Installing QROS with dev, agent, and TimesFM extras"
pip install --quiet -e ".[dev,agent,timesfm]"

echo "==> Checking required environment variables"
for var in OPENAI_API_KEY QROS_DATABASE_URL; do
  if [ -z "${!var:-}" ]; then
    echo "    WARNING: ${var} is not set (see .env.example)"
  fi
done

echo "==> Running offline test suite"
QROS_OFFLINE=1 python -m pytest -q
