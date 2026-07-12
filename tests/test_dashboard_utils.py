from __future__ import annotations

from datetime import date

from qros.dashboard.components import format_currency, format_date, format_percent


def test_dashboard_formatting_helpers() -> None:
    assert format_currency(1234.5) == "zł1,234.50"
    assert format_currency(2_500_000_000) == "zł2.50B"
    assert format_percent(0.1234) == "12.34%"
    assert format_date(date(2024, 1, 2)) == "2024-01-02"
