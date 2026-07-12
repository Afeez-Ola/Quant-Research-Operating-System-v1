from __future__ import annotations

from datetime import date

import pandas as pd

from qros.database.migrations import init_db
from qros.database.models import Filing
from qros.database.session import session_scope
from qros.research import sec_client
from qros.research.research_service import update_research_for_ticker
from qros.research.sec_client import get_cik_for_ticker, parse_recent_filings, save_filings_to_db
from qros.research.source_registry import company_sources_as_rows, get_company_source


def test_sec_ticker_to_cik_mapping(monkeypatch) -> None:
    monkeypatch.setattr(sec_client, "load_sec_ticker_cik_map", lambda: {"AAPL": "0000320193"})

    assert get_cik_for_ticker("aapl") == "0000320193"


def test_sec_filing_parser_filters_focus_forms() -> None:
    submissions = {
        "cik": "320193",
        "filings": {
            "recent": {
                "form": ["10-K", "4", "8-K"],
                "filingDate": ["2024-11-01", "2024-11-02", "2024-12-01"],
                "accessionNumber": [
                    "0000320193-24-000123",
                    "0000000000-24-1",
                    "0000320193-24-000456",
                ],
                "primaryDocument": ["aapl-20240928.htm", "xslF345X05/doc.xml", "aapl-8k.htm"],
                "primaryDocDescription": ["10-K", "Insider transaction", "8-K"],
            }
        },
    }

    frame = parse_recent_filings(submissions, "AAPL")

    assert frame["filing_type"].tolist() == ["10-K", "8-K"]
    assert frame.iloc[0]["filing_url"].startswith("https://www.sec.gov/Archives/edgar/data/")


def test_official_source_registry_lookup() -> None:
    source = get_company_source("AAPL")
    rows = company_sources_as_rows("AAPL")

    assert source is not None
    assert source["investor_relations_url"].startswith("https://investor.apple.com")
    assert {row["source_type"] for row in rows} >= {
        "website",
        "investor_relations",
        "press_releases",
    }


def test_duplicate_filing_prevention(tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros-test.db'}"
    init_db(db_url)
    frame = pd.DataFrame(
        [
            {
                "ticker": "AAPL",
                "cik": "0000320193",
                "filing_type": "10-K",
                "filing_date": date(2024, 11, 1),
                "accession_number": "0000320193-24-000123",
                "primary_document": "aapl-20240928.htm",
                "filing_url": "https://www.sec.gov/example",
                "source": "sec",
            }
        ]
    )

    first_count = save_filings_to_db(frame, db_url)
    second_count = save_filings_to_db(frame, db_url)

    with session_scope(db_url) as session:
        stored_count = session.query(Filing).count()
    assert first_count == 1
    assert second_count == 0
    assert stored_count == 1


def test_research_update_service_with_mocked_sec(monkeypatch, tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros-test.db'}"
    init_db(db_url)

    monkeypatch.setattr(
        "qros.research.research_service.get_cik_for_ticker", lambda ticker: "0000320193"
    )
    monkeypatch.setattr("qros.research.research_service.fetch_company_submissions", lambda cik: {})
    monkeypatch.setattr(
        "qros.research.research_service.parse_recent_filings",
        lambda submissions, ticker: pd.DataFrame(
            [
                {
                    "ticker": ticker,
                    "cik": "0000320193",
                    "filing_type": "10-K",
                    "filing_date": date(2024, 11, 1),
                    "accession_number": "0000320193-24-000123",
                    "primary_document": "aapl-20240928.htm",
                    "filing_url": "https://www.sec.gov/example",
                    "source": "sec",
                }
            ]
        ),
    )

    result = update_research_for_ticker("AAPL", db_url)

    assert result["status"] == "success"
    assert result["filings_added"] == 1
