"""Application settings loaded from environment / .env (pydantic-settings)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # General
    environment: str = "development"
    log_level: str = "INFO"

    # Database / cache
    database_url: str = (
        "postgresql+asyncpg://pulsegrid:change-me-strong-password@db:5432/pulsegrid"
    )
    redis_url: str = "redis://redis:6379/0"

    # Security
    secret_key: str = "change-me-generate-with-openssl-rand-hex-32"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Worker
    worker_concurrency: int = 10
    check_interval_seconds: int = 30
    check_timeout_seconds: int = 10

    # Startup behaviour
    seed_demo_data: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()