from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("QROS_RUN_LIVE") == "1" and os.environ.get("QROS_OFFLINE") != "1":
        return
    reason = (
        "QROS_OFFLINE=1 skips live network tests"
        if os.environ.get("QROS_OFFLINE") == "1"
        else "set QROS_RUN_LIVE=1 to run live network tests"
    )
    skip_live = pytest.mark.skip(reason=reason)
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)
