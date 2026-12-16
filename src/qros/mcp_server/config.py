"""Environment-based configuration; secrets are never committed."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QROS_", extra="ignore")

    monid_api_key: SecretStr | None = None
    offline: bool = False
    monid_allow_paid_calls: bool = False
    monid_max_cost_usd: float = Field(default=0.0, ge=0.0)
    request_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
