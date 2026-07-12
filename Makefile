.PHONY: install test lint format init-db ingest-prices compute-features forecast report dashboard

PYTHON ?= python
QROS = PYTHONPATH=src $(PYTHON) -m qros.cli

install:
	$(PYTHON) -m pip install ".[dev]"

test:
	pytest

lint:
	ruff check .

format:
	black src tests
	ruff check . --fix

init-db:
	$(QROS) init-db

ingest-prices:
	$(QROS) ingest-prices

compute-features:
	$(QROS) compute-features

forecast:
	$(QROS) forecast --model naive --horizon 30

report:
	$(QROS) generate-report

dashboard:
	$(QROS) run-dashboard
