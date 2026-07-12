from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import pandas as pd
import requests
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from qros.config import load_settings
from qros.database.models import Filing
from qros.database.session import session_scope

logger = logging.getLogger(__name__)

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession}/{document}"
FOCUS_FORMS = {"10-K", "10-Q", "8-K", "DEF 14A", "S-1"}


def _headers() -> dict[str, str]:
    return {
        "User-Agent": load_settings().sec.user_agent,
        "Accept-Encoding": "gzip, deflate",
    }


@lru_cache(maxsize=1)
def load_sec_ticker_cik_map() -> dict[str, str]:
    response = requests.get(SEC_TICKERS_URL, headers=_headers(), timeout=20)
    response.raise_for_status()
    data = response.json()
    mapping: dict[str, str] = {}
    for item in data.values():
        ticker = str(item.get("ticker", "")).upper()
        cik = str(item.get("cik_str", "")).zfill(10)
        if ticker and cik:
            mapping[ticker] = cik
    return mapping


def get_cik_for_ticker(ticker: str) -> str | None:
    return load_sec_ticker_cik_map().get(ticker.upper())


def fetch_company_submissions(cik: str) -> dict[str, Any]:
    padded_cik = str(cik).zfill(10)
    response = requests.get(
        SEC_SUBMISSIONS_URL.format(cik=padded_cik),
        headers=_headers(),
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def parse_recent_filings(submissions: dict[str, Any], ticker: str) -> pd.DataFrame:
    recent = submissions.get("filings", {}).get("recent", {})
    cik = str(submissions.get("cik", "")).zfill(10)
    forms = recent.get("form", [])
    filing_dates = recent.get("filingDate", [])
    accessions = recent.get("accessionNumber", [])
    documents = recent.get("primaryDocument", [])
    descriptions = recent.get("primaryDocDescription", [])
    rows = []
    for form, filing_date, accession, document, description in zip(
        forms,
        filing_dates,
        accessions,
        documents,
        descriptions,
        strict=False,
    ):
        if form not in FOCUS_FORMS:
            continue
        accession_no_dash = str(accession).replace("-", "")
        filing_url = SEC_ARCHIVES_URL.format(
            cik_int=int(cik),
            accession=accession_no_dash,
            document=document,
        )
        rows.append(
            {
                "ticker": ticker.upper(),
                "cik": cik,
                "filing_type": form,
                "filing_date": pd.to_datetime(filing_date).date(),
                "accession_number": accession,
                "primary_document": document,
                "description": description,
                "filing_url": filing_url,
                "source": "sec",
            }
        )
    return pd.DataFrame(rows)


def save_filings_to_db(df: pd.DataFrame, db_url: str | None = None) -> int:
    if df.empty:
        return 0
    records = df.drop(columns=["description"], errors="ignore").to_dict(orient="records")
    try:
        with session_scope(db_url) as session:
            statement = sqlite_insert(Filing).values(records)
            statement = statement.on_conflict_do_nothing(
                index_elements=["ticker", "accession_number", "primary_document"]
            )
            result = session.execute(statement)
            return int(result.rowcount or 0)
    except SQLAlchemyError as exc:
        logger.exception("Failed to save SEC filings: %s", exc)
        return 0
