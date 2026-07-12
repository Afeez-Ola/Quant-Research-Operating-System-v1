from __future__ import annotations

from datetime import date
from typing import Any

from qros.data.sources import AlphaVantageQuoteSource, FredApiMacroSource


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeRequests:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        return FakeResponse(self.payload)


def test_fred_api_source_uses_key_and_parses_observations(monkeypatch) -> None:
    fake_requests = FakeRequests(
        {
            "observations": [
                {"date": "2024-01-02", "value": "13.5"},
                {"date": "2024-01-03", "value": "."},
            ]
        }
    )
    monkeypatch.setitem(__import__("sys").modules, "requests", fake_requests)

    rows = FredApiMacroSource(api_key="fred-key").fetch(
        "VIXCLS",
        series_id="VIX",
        name="VIX",
        start=date(2024, 1, 1),
    )

    assert len(rows) == 1
    assert rows[0].series_id == "VIX"
    assert rows[0].value == 13.5
    assert fake_requests.calls[0]["params"]["api_key"] == "fred-key"


def test_alpha_vantage_quote_source_parses_global_quote(monkeypatch) -> None:
    fake_requests = FakeRequests(
        {
            "Global Quote": {
                "01. symbol": "AAPL",
                "05. price": "210.12",
                "06. volume": "12345",
                "07. latest trading day": "2026-06-18",
                "09. change": "1.23",
                "10. change percent": "0.59%",
            }
        }
    )
    monkeypatch.setitem(__import__("sys").modules, "requests", fake_requests)

    quote = AlphaVantageQuoteSource(api_key="alpha-key").fetch_quote("AAPL")

    assert quote["ticker"] == "AAPL"
    assert quote["price"] == 210.12
    assert quote["change_percent"] == 0.59
    assert fake_requests.calls[0]["params"]["apikey"] == "alpha-key"
