from __future__ import annotations

import argparse
import logging
import subprocess
import sys

import pandas as pd
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from qros.broker.base import BrokerError
from qros.broker.factory import create_trading212_adapter
from qros.broker.service import format_account_summary, format_positions
from qros.config import flatten_assets, load_assets, load_settings
from qros.data.features import compute_features
from qros.data.ingestion import backfill_prices, update_fundamentals, update_macro
from qros.data_ingestion.loaders import load_adjusted_close_frame
from qros.data_ingestion.yahoo import download_price_history, save_prices_to_db
from qros.database.migrations import init_and_seed
from qros.database.models import ReturnSeries, VolatilitySeries
from qros.database.session import session_scope
from qros.features.returns import calculate_returns_frame
from qros.features.volatility import calculate_volatility_frame
from qros.forecasting.evaluation import evaluate_forecast_for_ticker
from qros.forecasting.service import run_forecast_for_ticker, run_forecasts_for_all_assets
from qros.research.report_generator import generate_daily_report
from qros.research.research_service import (
    load_research_snapshot,
    update_research_for_all_tickers,
    update_research_for_ticker,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

SQLITE_BATCH_SIZE = 150


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qros", description="Quant Research Operating System")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_db = subparsers.add_parser("init-db", help="Create database tables and seed assets")
    init_db.set_defaults(func=cmd_init_db)

    ingest = subparsers.add_parser("ingest-prices", help="Download Yahoo Finance prices")
    ingest.add_argument("--ticker", action="append", help="Ticker to ingest; repeatable")
    ingest.set_defaults(func=cmd_ingest_prices)

    features = subparsers.add_parser("compute-features", help="Compute returns and volatility")
    features.set_defaults(func=cmd_compute_features)

    forecast = subparsers.add_parser("forecast", help="Run forecasts")
    forecast.add_argument("--ticker", help="Ticker to forecast. Defaults to all configured assets.")
    forecast.add_argument("--model", default=None, help="timesfm, naive, or naive_moving_average")
    forecast.add_argument("--horizon", type=int, default=None)
    forecast.set_defaults(func=cmd_forecast)

    evaluate = subparsers.add_parser("evaluate-forecasts", help="Evaluate forecasts with actuals")
    evaluate.add_argument("--ticker", help="Ticker to evaluate. Defaults to all configured assets.")
    evaluate.add_argument("--model", default="naive")
    evaluate.set_defaults(func=cmd_evaluate_forecasts)

    report = subparsers.add_parser("generate-report", help="Generate markdown research report")
    report.set_defaults(func=cmd_generate_report)

    update_research = subparsers.add_parser(
        "update-research", help="Refresh official research data"
    )
    research_target = update_research.add_mutually_exclusive_group(required=True)
    research_target.add_argument("--ticker", help="Ticker to refresh")
    research_target.add_argument("--all", action="store_true", help="Refresh all configured assets")
    update_research.set_defaults(func=cmd_update_research)

    show_research = subparsers.add_parser("show-research", help="Show stored research data")
    show_research.add_argument("--ticker", required=True)
    show_research.set_defaults(func=cmd_show_research)

    dashboard = subparsers.add_parser("run-dashboard", help="Start Streamlit dashboard")
    dashboard.add_argument("--port", type=int, default=8501, help="Dashboard port")
    dashboard.set_defaults(func=cmd_run_dashboard)

    broker = subparsers.add_parser("broker", help="Trading 212 account and portfolio commands")
    broker_sub = broker.add_subparsers(dest="broker_command", required=True)
    broker_account = broker_sub.add_parser("account", help="Show Trading 212 account summary")
    broker_account.set_defaults(func=cmd_broker_account)
    broker_positions = broker_sub.add_parser("positions", help="List Trading 212 open positions")
    broker_positions.set_defaults(func=cmd_broker_positions)
    broker_instruments = broker_sub.add_parser(
        "instruments", help="List Trading 212 tradable instruments"
    )
    broker_instruments.add_argument("--limit", type=int, default=20, help="Rows to print")
    broker_instruments.set_defaults(func=cmd_broker_instruments)
    return parser


def cmd_init_db(_args: argparse.Namespace) -> int:
    init_and_seed()
    logger.info("Database initialized and configured assets seeded.")
    return 0


def cmd_ingest_prices(args: argparse.Namespace) -> int:
    settings = load_settings()
    tickers = args.ticker or [ticker for ticker, _asset_class in flatten_assets(load_assets())]
    total = 0
    for ticker in tickers:
        frame = download_price_history(
            ticker,
            start=settings.market_data.start_date,
            interval=settings.market_data.interval,
        )
        total += save_prices_to_db(frame)
        logger.info("Saved %s price rows for %s", len(frame), ticker)
    warehouse_rows = backfill_prices(
        tickers,
        start=settings.market_data.start_date,
        interval=settings.market_data.interval,
    )
    fundamental_rows = update_fundamentals(tickers)
    macro_rows = update_macro(start=settings.market_data.start_date)
    logger.info("Ingestion complete. Rows processed: %s", total)
    logger.info(
        "Warehouse ingestion complete. Candles=%s fundamentals=%s macro=%s",
        warehouse_rows,
        fundamental_rows,
        macro_rows,
    )
    return 0


def cmd_compute_features(_args: argparse.Namespace) -> int:
    tickers = [ticker for ticker, _asset_class in flatten_assets()]
    price_frame = load_adjusted_close_frame(tickers)
    if price_frame.empty:
        logger.warning("No price data available. Run `qros ingest-prices` first.")
        return 1
    returns_frame = calculate_returns_frame(price_frame)
    volatility_frame = calculate_volatility_frame(returns_frame)
    _save_returns(returns_frame)
    _save_volatility(volatility_frame)
    warehouse_feature_rows = compute_features(tickers)
    logger.info("Computed features for %s tickers.", returns_frame["ticker"].nunique())
    logger.info("Computed %s warehouse feature rows.", warehouse_feature_rows)
    return 0


def cmd_forecast(args: argparse.Namespace) -> int:
    settings = load_settings()
    model_name = args.model or settings.forecasting.model
    horizon = args.horizon or settings.forecasting.default_horizon
    if args.ticker:
        frame = run_forecast_for_ticker(args.ticker, model_name=model_name, horizon=horizon)
        logger.info("Generated %s forecast rows for %s.", len(frame), args.ticker)
    else:
        results = run_forecasts_for_all_assets(model_name=model_name, horizon=horizon)
        logger.info("Generated forecasts for %s tickers.", len(results))
    return 0


def cmd_evaluate_forecasts(args: argparse.Namespace) -> int:
    tickers = (
        [args.ticker] if args.ticker else [ticker for ticker, _asset_class in flatten_assets()]
    )
    for ticker in tickers:
        metrics = evaluate_forecast_for_ticker(ticker, args.model)
        logger.info("%s: %s", ticker, metrics)
    return 0


def cmd_generate_report(_args: argparse.Namespace) -> int:
    path = generate_daily_report()
    logger.info("Generated report: %s", path)
    return 0


def cmd_update_research(args: argparse.Namespace) -> int:
    init_and_seed()
    if args.all:
        results = update_research_for_all_tickers()
        logger.info("Research update complete for %s tickers.", len(results))
        for result in results:
            logger.info("%s", result)
        return 0
    result = update_research_for_ticker(args.ticker)
    logger.info("%s", result)
    return 0 if result.get("status") == "success" else 1


def cmd_show_research(args: argparse.Namespace) -> int:
    snapshot = load_research_snapshot(args.ticker)
    profile = snapshot["profile"]
    if profile is None:
        logger.info("No company profile stored for %s. Run update-research first.", args.ticker)
    else:
        logger.info(
            "%s | CIK=%s | IR=%s",
            profile.company_name or profile.ticker,
            profile.cik or "N/A",
            profile.investor_relations_url or "N/A",
        )
    logger.info("Official sources: %s", len(snapshot["sources"]))
    logger.info("SEC filings: %s", len(snapshot["filings"]))
    logger.info("Research items: %s", len(snapshot["items"]))
    return 0


def cmd_broker_account(_args: argparse.Namespace) -> int:
    try:
        adapter = create_trading212_adapter()
    except BrokerError as exc:
        logger.error("%s", exc)
        return 1
    try:
        summary = adapter.get_account()
    except BrokerError as exc:
        logger.error("Trading 212 account request failed: %s", exc)
        return 1
    logger.info("\n%s", format_account_summary(summary))
    return 0


def cmd_broker_positions(_args: argparse.Namespace) -> int:
    try:
        adapter = create_trading212_adapter()
    except BrokerError as exc:
        logger.error("%s", exc)
        return 1
    try:
        positions = adapter.list_positions()
    except BrokerError as exc:
        logger.error("Trading 212 positions request failed: %s", exc)
        return 1
    logger.info("\n%s", format_positions(positions))
    return 0


def cmd_broker_instruments(args: argparse.Namespace) -> int:
    try:
        adapter = create_trading212_adapter()
    except BrokerError as exc:
        logger.error("%s", exc)
        return 1
    try:
        instruments = adapter.list_instruments()
    except BrokerError as exc:
        logger.error("Trading 212 instruments request failed: %s", exc)
        return 1
    limit = max(args.limit, 1)
    for instrument in instruments[:limit]:
        logger.info(
            "%s | %s | %s",
            instrument.symbol,
            instrument.name or "N/A",
            instrument.currency or "N/A",
        )
    if len(instruments) > limit:
        logger.info("Showing %s of %s instruments. Use --limit to see more.", limit, len(instruments))
    else:
        logger.info("Listed %s instruments.", len(instruments))
    return 0


def cmd_run_dashboard(args: argparse.Namespace) -> int:
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "src/qros/dashboard/app.py",
        "--server.address=0.0.0.0",
        f"--server.port={args.port}",
        "--server.headless=true",
    ]
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        logger.info("Dashboard stopped.")
        return 130


def _save_returns(frame: pd.DataFrame) -> None:
    records = [
        {
            "ticker": row["ticker"],
            "date": pd.Timestamp(row["date"]).date(),
            "simple_return": float(row["simple_return"]),
            "log_return": float(row["log_return"]),
        }
        for row in frame.dropna(subset=["simple_return", "log_return"]).to_dict(orient="records")
    ]
    if not records:
        return
    with session_scope() as session:
        for batch in _batched(records, SQLITE_BATCH_SIZE):
            statement = sqlite_insert(ReturnSeries).values(batch)
            statement = statement.on_conflict_do_update(
                index_elements=["ticker", "date"],
                set_={
                    "simple_return": statement.excluded.simple_return,
                    "log_return": statement.excluded.log_return,
                },
            )
            session.execute(statement)


def _save_volatility(frame: pd.DataFrame) -> None:
    records = []
    for row in frame.to_dict(orient="records"):
        records.append(
            {
                "ticker": row["ticker"],
                "date": pd.Timestamp(row["date"]).date(),
                "rolling_vol_21": _optional_float(row["rolling_vol_21"]),
                "rolling_vol_63": _optional_float(row["rolling_vol_63"]),
                "rolling_vol_252": _optional_float(row["rolling_vol_252"]),
            }
        )
    if not records:
        return
    with session_scope() as session:
        for batch in _batched(records, SQLITE_BATCH_SIZE):
            statement = sqlite_insert(VolatilitySeries).values(batch)
            statement = statement.on_conflict_do_update(
                index_elements=["ticker", "date"],
                set_={
                    "rolling_vol_21": statement.excluded.rolling_vol_21,
                    "rolling_vol_63": statement.excluded.rolling_vol_63,
                    "rolling_vol_252": statement.excluded.rolling_vol_252,
                },
            )
            session.execute(statement)


def _optional_float(value: object) -> float | None:
    return float(value) if pd.notna(value) else None


def _batched(records: list[dict], batch_size: int) -> list[list[dict]]:
    return [records[index : index + batch_size] for index in range(0, len(records), batch_size)]


if __name__ == "__main__":
    raise SystemExit(main())
