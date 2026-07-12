"""Broker adapter factories backed by environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests

from qros.broker.base import BrokerError
from qros.broker.models import Environment
from qros.broker.trading212 import Trading212Adapter

_ENV_LOADED = False


class RequestsHttpClient:
    """Thin wrapper so ``Trading212Adapter`` can use ``requests`` in production."""

    def __init__(self, timeout: float = 30.0) -> None:
        self._session = requests.Session()
        self._timeout = timeout

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json: dict[str, Any] | None,
    ) -> requests.Response:
        return self._session.request(
            method,
            url,
            headers=headers,
            json=json,
            timeout=self._timeout,
        )


def trading212_credentials_configured() -> bool:
    """Return True when both Trading 212 credential env vars are set."""

    _load_dotenv_once()
    return bool(os.getenv("TRADING212_API_KEY")) and bool(os.getenv("TRADING212_API_SECRET"))


def load_trading212_environment() -> Environment:
    """Resolve demo vs live from ``TRADING212_ENV`` (defaults to demo)."""

    _load_dotenv_once()
    env = os.getenv("TRADING212_ENV", "demo").strip().lower()
    return Environment.LIVE if env == "live" else Environment.DEMO


def create_trading212_adapter(
    *,
    api_key: str | None = None,
    api_secret: str | None = None,
    environment: Environment | None = None,
    http: Any | None = None,
) -> Trading212Adapter:
    """Build a Trading 212 adapter from explicit args or environment variables."""

    _load_dotenv_once()
    resolved_key = api_key or os.getenv("TRADING212_API_KEY", "")
    resolved_secret = api_secret or os.getenv("TRADING212_API_SECRET", "")
    if not resolved_key or not resolved_secret:
        raise BrokerError(
            "Trading 212 credentials missing. Set TRADING212_API_KEY and TRADING212_API_SECRET."
        )
    return Trading212Adapter(
        api_key=resolved_key,
        api_secret=resolved_secret,
        http=http or RequestsHttpClient(),
        environment=environment or load_trading212_environment(),
    )


def _load_dotenv_once() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    if os.getenv("QROS_DISABLE_DOTENV"):
        return
    env_path = _find_dotenv()
    if env_path is None:
        return
    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = _clean_env_value(value)


def _find_dotenv() -> Path | None:
    candidates = [Path.cwd(), *Path(__file__).resolve().parents]
    for directory in candidates:
        env_path = directory / ".env"
        if env_path.exists():
            return env_path
    return None


def _clean_env_value(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        return cleaned[1:-1]
    return cleaned
