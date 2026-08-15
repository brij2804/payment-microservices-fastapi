from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Payments-service configuration.

    Reads from the environment / ``.env``. Defaults to a local SQLite file so
    the service runs with zero setup; set ``PAYMENTS_DATABASE_URL`` to point at
    Postgres.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./payments.db",
        validation_alias="PAYMENTS_DATABASE_URL",
    )
    stripe_webhook_secret: str = Field(
        default="whsec_dev_secret",
        validation_alias="STRIPE_WEBHOOK_SECRET",
    )
    # Idempotency-Key storage. Unset -> in-process fallback (dev/tests only).
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")
    sql_echo: bool = Field(default=False, validation_alias="PAYMENTS_SQL_ECHO")


settings = Settings()
