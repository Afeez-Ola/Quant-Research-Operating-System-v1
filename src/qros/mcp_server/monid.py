"""Cost-guarded Monid HTTP client."""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

from .config import Settings


class PaidCallDisabled(RuntimeError):
    """Raised when policy prevents a Monid paid endpoint call."""


class MonidClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()

    def run(
        self,
        provider: str,
        endpoint: str,
        input_data: dict[str, Any],
        estimated_cost: float,
    ) -> dict[str, Any]:
        """Run an endpoint only when paid calls are enabled and under the configured cap."""
        if self.settings.offline or not self.settings.monid_allow_paid_calls:
            raise PaidCallDisabled(
                "Paid Monid calls are disabled. Set QROS_MONID_ALLOW_PAID_CALLS=true explicitly."
            )
        if estimated_cost > self.settings.monid_max_cost_usd:
            raise PaidCallDisabled(
                f"Estimated cost ${estimated_cost:.6f} exceeds configured cost cap "
                f"${self.settings.monid_max_cost_usd:.6f}."
            )
        if not self.settings.monid_api_key or not self.settings.monid_api_key.get_secret_value():
            raise PaidCallDisabled("QROS_MONID_API_KEY is required for Monid calls.")
        payload = {
            "provider": provider,
            "endpoint": endpoint,
            "input": input_data,
            "maxCost": estimated_cost,
            "idempotencyKey": f"qros-{uuid.uuid4()}",
            "tag": "qros-financial-intelligence",
        }
        headers = {"Authorization": f"Bearer {self.settings.monid_api_key.get_secret_value()}"}
        deadline = time.monotonic() + self.settings.request_timeout_seconds
        with httpx.Client(timeout=self.settings.request_timeout_seconds) as client:
            response = client.post(
                "https://api.monid.ai/v1/run",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            while result.get("status") in {"READY", "RUNNING"}:
                run_id = result.get("runId")
                if not isinstance(run_id, str) or not run_id.isascii() or not run_id.isalnum():
                    raise RuntimeError("Monid returned an invalid run ID")
                remaining = deadline - time.monotonic()
                if remaining <= 0.25:
                    raise RuntimeError(f"Monid run {run_id} is still pending")
                time.sleep(0.25)
                response = client.get(
                    f"https://api.monid.ai/v1/runs/{run_id}",
                    headers=headers,
                    timeout=remaining - 0.25,
                )
                response.raise_for_status()
                result = response.json()
        if result.get("status") != "COMPLETED":
            raise RuntimeError(
                f"Monid run did not succeed: {result.get('reason') or result.get('status')}"
            )
        status = (result.get("providerResponse") or {}).get("httpStatus")
        if status is not None and not 200 <= status < 300:
            raise RuntimeError(f"Monid provider returned HTTP {status}")
        return result

    def price_history(self, ticker: str, country: str = "US", timeframe: str = "1Y") -> Any:
        return self.run(
            "defillama",
            "/equities/v1/price-history",
            {"queryParams": {"ticker": ticker, "country": country, "timeframe": timeframe}},
            0.0006,
        ).get("output")

    def statements(self, ticker: str, country: str = "US") -> Any:
        return self.run(
            "defillama",
            "/equities/v1/statements",
            {"queryParams": {"ticker": ticker, "country": country}},
            0.0006,
        ).get("output")

    def company_news(self, ticker: str, limit: int = 10) -> Any:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        cost = 0.002 * ((limit + 9) // 10)
        return self.run(
            "context.dev",
            "/news/search",
            {
                "body": {
                    "searchBy": {
                        "type": "entity",
                        "entity": {"type": "ticker", "ticker": ticker},
                    },
                    "sortBy": {"type": "newest"},
                    "limit": limit,
                }
            },
            cost,
        ).get("output")
