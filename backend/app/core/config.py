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

    # Rate limiting (auth endpoints — /api/v1/auth/*)
    rate_limit_auth_per_minute: int = 20
    rate_limit_window_seconds: int = 60

    # SSRF guard (app.core.ssrf): tenant-supplied URLs/hosts must resolve
    # to public IPs. The opt-in below is for self-hosted deployments whose
    # tenants are trusted to point monitors at internal targets; the
    # per-host allowlist is the narrower alternative.
    ssrf_allow_private_targets: bool = False
    ssrf_allowed_hosts: str = ""

    # Worker
    worker_concurrency: int = 10
    check_interval_seconds: int = 30
    check_timeout_seconds: int = 10

    # Alerting (SMTP). When smtp_host is unset (the default), email alerts
    # fall back to log-only delivery for local development.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "alerts@pulsegrid.dev"

    # Startup behaviour
    seed_demo_data: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
