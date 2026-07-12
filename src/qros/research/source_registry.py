from __future__ import annotations

from typing import Any

OFFICIAL_COMPANY_SOURCES: dict[str, dict[str, str]] = {
    "AAPL": {
        "company_name": "Apple Inc.",
        "website": "https://www.apple.com",
        "investor_relations_url": "https://investor.apple.com/investor-relations/default.aspx",
        "press_releases_url": "https://www.apple.com/newsroom/",
        "annual_reports_url": "https://investor.apple.com/sec-filings/default.aspx",
    },
    "MSFT": {
        "company_name": "Microsoft Corporation",
        "website": "https://www.microsoft.com",
        "investor_relations_url": "https://www.microsoft.com/en-us/investor",
        "press_releases_url": "https://news.microsoft.com/source/",
        "annual_reports_url": "https://www.microsoft.com/en-us/investor/annual-reports.aspx",
    },
    "NVDA": {
        "company_name": "NVIDIA Corporation",
        "website": "https://www.nvidia.com",
        "investor_relations_url": "https://investor.nvidia.com/home/default.aspx",
        "press_releases_url": "https://nvidianews.nvidia.com/",
        "annual_reports_url": "https://investor.nvidia.com/financial-info/sec-filings/default.aspx",
    },
    "JPM": {
        "company_name": "JPMorgan Chase & Co.",
        "website": "https://www.jpmorganchase.com",
        "investor_relations_url": "https://www.jpmorganchase.com/ir",
        "press_releases_url": "https://www.jpmorganchase.com/news-stories",
        "annual_reports_url": "https://www.jpmorganchase.com/ir/annual-report",
    },
    "XOM": {
        "company_name": "Exxon Mobil Corporation",
        "website": "https://corporate.exxonmobil.com",
        "investor_relations_url": "https://corporate.exxonmobil.com/investors",
        "press_releases_url": "https://corporate.exxonmobil.com/news",
        "annual_reports_url": "https://corporate.exxonmobil.com/investors/sec-filings",
    },
    "GOOGL": {
        "company_name": "Alphabet Inc.",
        "website": "https://abc.xyz",
        "investor_relations_url": "https://abc.xyz/investor/",
        "press_releases_url": "https://abc.xyz/investor/news/",
        "annual_reports_url": "https://abc.xyz/investor/",
    },
    "AMZN": {
        "company_name": "Amazon.com, Inc.",
        "website": "https://www.aboutamazon.com",
        "investor_relations_url": "https://ir.aboutamazon.com",
        "press_releases_url": "https://www.aboutamazon.com/news",
        "annual_reports_url": "https://ir.aboutamazon.com/annual-reports-proxies-and-shareholder-letters",
    },
    "META": {
        "company_name": "Meta Platforms, Inc.",
        "website": "https://about.meta.com",
        "investor_relations_url": "https://investor.atmeta.com",
        "press_releases_url": "https://about.fb.com/news/",
        "annual_reports_url": "https://investor.atmeta.com/financials/",
    },
    "TSLA": {
        "company_name": "Tesla, Inc.",
        "website": "https://www.tesla.com",
        "investor_relations_url": "https://ir.tesla.com",
        "press_releases_url": "https://www.tesla.com/blog",
        "annual_reports_url": "https://ir.tesla.com/sec-filings",
    },
}


OFFICIAL_MACRO_SOURCES: dict[str, dict[str, str]] = {
    "Federal Reserve": {
        "source_type": "central_bank",
        "url": "https://www.federalreserve.gov/newsevents/pressreleases.htm",
    },
    "European Central Bank": {
        "source_type": "central_bank",
        "url": "https://www.ecb.europa.eu/press/html/index.en.html",
    },
    "U.S. Treasury": {
        "source_type": "government",
        "url": "https://home.treasury.gov/news/press-releases",
    },
    "Bureau of Labor Statistics": {
        "source_type": "government",
        "url": "https://www.bls.gov/bls/newsrels.htm",
    },
    "U.S. Energy Information Administration": {
        "source_type": "energy",
        "url": "https://www.eia.gov/pressroom/",
    },
    "Eurostat": {
        "source_type": "government",
        "url": "https://ec.europa.eu/eurostat/news/news-releases",
    },
    "IMF": {
        "source_type": "multilateral",
        "url": "https://www.imf.org/en/News",
    },
    "World Bank": {
        "source_type": "multilateral",
        "url": "https://www.worldbank.org/en/news",
    },
}


def get_company_source(ticker: str) -> dict[str, str] | None:
    return OFFICIAL_COMPANY_SOURCES.get(ticker.upper())


def company_sources_as_rows(ticker: str) -> list[dict[str, Any]]:
    source = get_company_source(ticker)
    if not source:
        return []
    labels = {
        "website": "Official Website",
        "investor_relations_url": "Investor Relations",
        "press_releases_url": "Press Releases",
        "annual_reports_url": "Annual Reports",
    }
    rows = []
    for key, name in labels.items():
        if url := source.get(key):
            rows.append(
                {
                    "ticker": ticker.upper(),
                    "source_type": key.replace("_url", ""),
                    "source_name": name,
                    "url": url,
                    "is_official": True,
                }
            )
    return rows
