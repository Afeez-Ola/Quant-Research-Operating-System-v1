from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(os.getenv("QROS_PROJECT_ROOT", Path.cwd())).resolve()


class DatabaseSettings(BaseModel):
    url: str = "sqlite:///data/qros.db"


class MarketDataSettings(BaseModel):
    start_date: str = "2018-01-01"
    interval: str = "1d"


class ForecastingSettings(BaseModel):
    default_horizon: int = 30
    context_length: int = 512
    model: str = "timesfm"


class DashboardSettings(BaseModel):
    title: str = "Quant Research Operating System"


class SecSettings(BaseModel):
    user_agent: str = "QROS Research App afeezbolajiola@gmail.com"


class Settings(BaseModel):
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    market_data: MarketDataSettings = Field(default_factory=MarketDataSettings)
    forecasting: ForecastingSettings = Field(default_factory=ForecastingSettings)
    dashboard: DashboardSettings = Field(default_factory=DashboardSettings)
    sec: SecSettings = Field(default_factory=SecSettings)


def resolve_project_path(path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_settings(path: str | Path | None = None) -> Settings:
    settings_path = path or os.getenv("QROS_SETTINGS_PATH", "config/settings.yaml")
    data = _read_yaml(resolve_project_path(settings_path))
    settings = Settings.model_validate(data)
    if database_url := os.getenv("QROS_DATABASE_URL"):
        settings.database.url = database_url
    return settings


def load_assets(path: str | Path | None = None) -> dict[str, list[str]]:
    assets_path = path or os.getenv("QROS_ASSETS_PATH", "config/assets.yaml")
    data = _read_yaml(resolve_project_path(assets_path))
    return {asset_class: list(tickers or []) for asset_class, tickers in data.items()}


def flatten_assets(assets: dict[str, list[str]] | None = None) -> list[tuple[str, str]]:
    asset_map = assets or load_assets()
    return [
        (ticker, asset_class) for asset_class, tickers in asset_map.items() for ticker in tickers
    ]
