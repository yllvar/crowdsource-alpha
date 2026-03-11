"""
CrowdQuant Platform — Application Settings.

Environment-driven configuration with validation at startup.
All secrets come from environment variables — never hardcoded.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class AppEnvironment(str, Enum):
    """Application deployment environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Platform-wide settings, validated from environment variables."""

    # --- Application ---
    app_env: AppEnvironment = AppEnvironment.DEVELOPMENT
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    instance_id: str = "local-dev"

    # --- Database (Neon PostgreSQL) ---
    database_url: str = Field(
        ...,
        description="Neon PostgreSQL connection string (asyncpg compatible)",
    )

    # --- Redis (Railway) ---
    redis_url: str = Field(
        ...,
        description="Railway Redis URL for streams + caching",
    )

    # --- Auth ---
    jwt_secret: str = Field(
        ...,
        min_length=32,
        description="JWT signing secret (min 32 chars)",
    )
    service_shared_secret: str = Field(
        ...,
        min_length=16,
        description="HMAC shared secret for service-to-service auth",
    )

    # --- Feature Flags ---
    enable_calibration: bool = True
    scoring_batch_size: int = Field(default=10, ge=1, le=1000)

    # --- Monitoring ---
    prometheus_pushgateway: str | None = None
    grafana_cloud_token: str | None = None

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Ensure Neon connections use SSL."""
        if "neon.tech" in v and "sslmode" not in v:
            return f"{v}?sslmode=require"
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Normalize log level to uppercase."""
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalized = v.upper()
        if normalized not in allowed:
            msg = f"log_level must be one of {allowed}, got '{v}'"
            raise ValueError(msg)
        return normalized

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.app_env == AppEnvironment.PRODUCTION

    @property
    def asyncpg_url(self) -> str:
        """Return asyncpg-compatible connection string."""
        url = self.database_url
        # Convert sqlalchemy-style URL to raw asyncpg if needed
        if url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
        return url

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings loader — validates env vars once at startup."""
    return Settings()
