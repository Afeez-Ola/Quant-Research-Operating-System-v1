"""Normalize research output while retaining evidence links."""

from __future__ import annotations

from typing import Any


def normalize_research(company: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    payload = payload or {}
    articles = payload.get("articles") or payload.get("results") or payload.get("data") or []
    sources = []
    for article in articles:
        url = article.get("url")
        if not url:
            continue
        source = article.get("source") or {}
        sources.append(
            {
                "headline": article.get("headline") or article.get("title"),
                "summary": article.get("description") or article.get("summary"),
                "url": url,
                "publisher": source.get("name") if isinstance(source, dict) else str(source),
                "published_at": article.get("published_at") or article.get("publishedAt"),
                "article_type": article.get("article_type") or article.get("type"),
            }
        )
    return {
        "company": company.upper(),
        "source_count": len(sources),
        "sources": sources,
        "notice": "Source summaries are third-party data; verify material facts before decisions.",
    }
