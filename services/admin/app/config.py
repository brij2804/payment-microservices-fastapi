from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Admin/Ops-service configuration."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./admin.db",
        validation_alias="ADMIN_DATABASE_URL",
    )
    sql_echo: bool = Field(default=False, validation_alias="ADMIN_SQL_ECHO")


settings = Settings()
