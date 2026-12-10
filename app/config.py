"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the API Gateway."""

    app_name: str = "Enterprise System Integration API Gateway"
    app_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    api_key: str = "ep-gateway-secret-key-2026"
    database_url: str = "sqlite:///./integration_gateway.db"

    itsm_webhook_url: str = "http://localhost:8001/webhooks/itsm"
    webhook_timeout_seconds: float = 5.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
