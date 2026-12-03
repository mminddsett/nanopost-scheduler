"""Settings, loaded from environment variables / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE = {"", "change-me", "secret", "changeme"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "nanopost-scheduler"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    # Same Supabase project as NanoPost, through the transaction pooler (port 6543).
    # Our tables live in their own Postgres schema, see DB_SCHEMA.
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
    DB_SCHEMA: str = "scheduler"

    # Own secret: tokens from NanoPost are NOT valid here, and ours are not valid there.
    SCHEDULER_JWT_SECRET: str = "change-me"
    TOKEN_EXPIRE_DAYS: int = 365

    # Login brute-force protection (per IP + email).
    LOGIN_MAX_ATTEMPTS: int = 10
    LOGIN_WINDOW_SECONDS: int = 300


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.DEBUG and settings.SCHEDULER_JWT_SECRET in _INSECURE:
        raise RuntimeError(
            "SCHEDULER_JWT_SECRET is unset or default. Generate one with:\n"
            "  python3 -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )
    if not settings.DB_SCHEMA.isidentifier():
        raise RuntimeError("DB_SCHEMA must be a plain identifier")
    return settings
