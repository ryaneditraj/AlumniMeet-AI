"""Application configuration (server-side only; never exposed to the frontend)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")

    app_name: str = "AlumniMeet AI"
    environment: str = "development"
    debug: bool = True

    # Public base URL of the frontend (used in emails / links, if any)
    frontend_url: str = "http://localhost:3000"

    # Database: when DATABASE_URL is unset we bootstrap a local pgserver
    # (PostgreSQL + pgvector from PyPI) under backend/data/pg.
    database_url: str = ""
    pg_data_dir: str = str(BACKEND_ROOT / "data" / "pg")

    # Auth
    jwt_secret: str = "dev-only-secret-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    pbkdf2_iterations: int = 390_000

    # Secrets encryption (AI provider keys at rest). Derived from jwt_secret
    # unless explicitly provided; production must set a dedicated value.
    secrets_key: str = ""

    # Rate limiting (in-memory, per process)
    auth_rate_limit_per_minute: int = 30
    ai_rate_limit_per_minute: int = 60

    # AI service behaviour
    ai_request_timeout_seconds: float = 45.0
    ai_max_retries: int = 2
    ai_retry_backoff_seconds: float = 0.75

    # Uploads (CV etc.)
    upload_dir: str = str(BACKEND_ROOT / "uploads")
    max_upload_mb: int = 10

    # Feature flags
    allow_registration: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
