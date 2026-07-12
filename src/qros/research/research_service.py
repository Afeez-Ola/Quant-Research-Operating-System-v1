from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from qros.config import flatten_assets
from qros.database.models import (
    CompanyProfile,
    Filing,
    OfficialSource,
    ResearchItem,
    ResearchUpdateLog,
)
from qros.database.session import session_scope
from qros.research.sec_client import (
    fetch_company_submissions,
    get_cik_for_ticker,
    parse_recent_filings,
    save_filings_to_db,
)
from qros.research.source_registry import company_sources_as_rows, get_company_source

logger = logging.getLogger(__name__)


def refresh_company_profile(ticker: str, db_url: str | None = None) -> CompanyProfile | None:
    normalized = ticker.upper()
    source = get_company_source(normalized) or {}
    cik = get_cik_for_ticker(normalized)
    if not source and not cik:
        return None

    record = {
        "ticker": normalized,
        "company_name": source.get("company_name"),
        "website": source.get("website"),
        "investor_relations_url": source.get("investor_relations_url"),
        "press_releases_url": source.get("press_releases_url"),
        "annual_reports_url": source.get("annual_reports_url"),
        "cik": cik,
        "source": "qros_registry_sec",
        "updated_at": datetime.utcnow(),
    }
    with session_scope(db_url) as session:
        statement = sqlite_insert(CompanyProfile).values(record)
        statement = statement.on_conflict_do_update(
            index_elements=["ticker"],
            set_={key: statement.excluded[key] for key in record if key != "ticker"},
        )
        session.execute(statement)
        return session.query(CompanyProfile).filter(CompanyProfile.ticker == normalized).one()


def refresh_official_sources(ticker: str, db_url: str | None = None) -> int:
    rows = company_sources_as_rows(ticker)
    if not rows:
        return 0
    with session_scope(db_url) as session:
        statement = sqlite_insert(OfficialSource).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=["ticker", "source_type", "url"],
            set_={
                "source_name": statement.excluded.source_name,
                "is_official": statement.excluded.is_official,
                "updated_at": datetime.utcnow(),
            },
        )
        result = session.execute(statement)
        return int(result.rowcount or 0)


def refresh_sec_filings(ticker: str, db_url: str | None = None) -> int:
    cik = get_cik_for_ticker(ticker)
    if not cik:
        logger.info("No SEC CIK found for %s", ticker)
        return 0
    submissions = fetch_company_submissions(cik)
    filings = parse_recent_filings(submissions, ticker)
    return save_filings_to_db(filings, db_url)


def refresh_research_items(ticker: str, db_url: str | None = None) -> int:
    normalized = ticker.upper()
    rows = []
    with session_scope(db_url) as session:
        filings = (
            session.query(Filing)
            .filter(Filing.ticker == normalized)
            .order_by(Filing.filing_date.desc())
            .limit(20)
            .all()
        )
    for filing in filings:
        rows.append(
            {
                "ticker": normalized,
                "title": f"{filing.filing_type} filing",
                "url": filing.filing_url,
                "source_name": "SEC EDGAR",
                "source_type": "sec_filing",
                "published_at": (
                    pd.Timestamp(filing.filing_date).to_pydatetime() if filing.filing_date else None
                ),
                "summary": f"Official SEC {filing.filing_type} filing.",
                "is_official": True,
            }
        )
    source = get_company_source(normalized)
    if source and source.get("press_releases_url"):
        rows.append(
            {
                "ticker": normalized,
                "title": "Official press releases",
                "url": source["press_releases_url"],
                "source_name": source.get("company_name", normalized),
                "source_type": "official_company_news",
                "published_at": None,
                "summary": "Official company press release source.",
                "is_official": True,
            }
        )
    if not rows:
        return 0
    with session_scope(db_url) as session:
        statement = sqlite_insert(ResearchItem).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=["ticker", "url"],
            set_={
                "title": statement.excluded.title,
                "source_name": statement.excluded.source_name,
                "source_type": statement.excluded.source_type,
                "summary": statement.excluded.summary,
                "is_official": statement.excluded.is_official,
            },
        )
        result = session.execute(statement)
        return int(result.rowcount or 0)


def update_research_for_ticker(ticker: str, db_url: str | None = None) -> dict[str, int | str]:
    normalized = ticker.upper()
    try:
        refresh_company_profile(normalized, db_url)
        sources_added = refresh_official_sources(normalized, db_url)
        filings_added = refresh_sec_filings(normalized, db_url)
        items_added = refresh_research_items(normalized, db_url)
        _log_update(normalized, "success", items_added, filings_added, None, db_url)
        return {
            "ticker": normalized,
            "status": "success",
            "sources_added": sources_added,
            "filings_added": filings_added,
            "items_added": items_added,
        }
    except Exception as exc:
        logger.exception("Research update failed for %s: %s", normalized, exc)
        _log_update(normalized, "failed", 0, 0, str(exc), db_url)
        return {"ticker": normalized, "status": "failed", "error": str(exc)}


def update_research_for_all_tickers(db_url: str | None = None) -> list[dict[str, int | str]]:
    return [update_research_for_ticker(ticker, db_url) for ticker, _asset_class in flatten_assets()]


def load_research_snapshot(ticker: str, db_url: str | None = None) -> dict[str, object]:
    normalized = ticker.upper()
    with session_scope(db_url) as session:
        profile = session.query(CompanyProfile).filter(CompanyProfile.ticker == normalized).first()
        sources = (
            session.query(OfficialSource)
            .filter(OfficialSource.ticker == normalized)
            .order_by(OfficialSource.source_type)
            .all()
        )
        filings = (
            session.query(Filing)
            .filter(Filing.ticker == normalized)
            .order_by(Filing.filing_date.desc())
            .limit(20)
            .all()
        )
        items = (
            session.query(ResearchItem)
            .filter(ResearchItem.ticker == normalized)
            .order_by(ResearchItem.published_at.desc().nullslast(), ResearchItem.created_at.desc())
            .limit(20)
            .all()
        )
        last_log = (
            session.query(ResearchUpdateLog)
            .filter(ResearchUpdateLog.ticker == normalized)
            .order_by(ResearchUpdateLog.created_at.desc())
            .first()
        )
    return {
        "profile": profile,
        "sources": sources,
        "filings": filings,
        "items": items,
        "last_log": last_log,
    }


def _log_update(
    ticker: str,
    status: str,
    items_added: int,
    filings_added: int,
    error_message: str | None,
    db_url: str | None = None,
) -> None:
    with session_scope(db_url) as session:
        session.add(
            ResearchUpdateLog(
                ticker=ticker,
                status=status,
                items_added=items_added,
                filings_added=filings_added,
                error_message=error_message,
            )
        )
