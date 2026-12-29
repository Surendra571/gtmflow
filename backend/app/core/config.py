from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven application configuration."""

    model_config = SettingsConfigDict(
        env_file=("../.env", "../.env.local", ".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "GTMFlow API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    rate_limit_per_minute: int = 120
    sentry_dsn: str = ""

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Database (Neon PostgreSQL: pooled for app, direct unpooled for migrations)
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/gtmflow"
    database_url_unpooled: str = ""
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    @staticmethod
    def _normalize_pg_url(url: str) -> str:
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def sqlalchemy_database_url(self) -> str:
        return self._normalize_pg_url(self.database_url)

    @property
    def migration_database_url(self) -> str:
        return self._normalize_pg_url(self.database_url_unpooled or self.database_url)

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # External Integrations (configured via env vars; never hardcoded)
    clerk_secret_key: str = ""
    clerk_jwks_url: str = ""
    clerk_issuer: str = ""
    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = ""
    ai_provider: Literal["anthropic", "xai"] = "anthropic"
    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-3-7-sonnet-latest"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    resend_api_key: str = ""
    resend_from_email: str = "GTMFlow <notifications@gtmflow.dev>"
    credentials_encryption_key: str = ""

    # HubSpot OAuth & API
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""
    hubspot_redirect_uri: str = "http://localhost:5173/integrations"
    hubspot_api_base_url: str = "https://api.hubapi.com"

    # Webhook Signing Secrets
    clerk_webhook_secret: str = ""
    hubspot_webhook_secret: str = ""
    resend_webhook_secret: str = ""

    # Imports
    max_import_file_bytes: int = 10 * 1024 * 1024  # 10 MB
    import_staging_dir: str = ".staging_imports"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def validate_production_settings(settings: Settings) -> list[str]:
    """Return a list of production configuration issues (empty when safe)."""
    if settings.app_env != "production":
        return []
    issues: list[str] = []
    if settings.debug:
        issues.append("DEBUG must be False in production.")
    if not settings.credentials_encryption_key:
        issues.append("CREDENTIALS_ENCRYPTION_KEY must be set in production.")
    if "*" in settings.cors_origins:
        issues.append("CORS_ORIGINS must not contain wildcard '*' in production.")
    if not settings.clerk_secret_key and not settings.clerk_jwks_url:
        issues.append("CLERK_SECRET_KEY or CLERK_JWKS_URL must be configured in production.")
    return issues
