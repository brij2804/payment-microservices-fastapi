from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Rewards/Loyalty-service configuration."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./rewards.db",
        validation_alias="REWARDS_DATABASE_URL",
    )
    # Minor currency units credited per redeemed point (configured centrally,
    # per the spec — not part of the request).
    points_conversion_rate: int = Field(default=1, validation_alias="POINTS_CONVERSION_RATE")
    default_currency: str = Field(default="USD", validation_alias="REWARDS_DEFAULT_CURRENCY")
    # Idempotency-Key storage. Unset -> in-process fallback (dev/tests only).
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")
    sql_echo: bool = Field(default=False, validation_alias="REWARDS_SQL_ECHO")


settings = Settings()
