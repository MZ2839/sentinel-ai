"""Application settings, read from SENTINEL_* environment variables or a .env file."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_", env_file=("../.env", ".env"), extra="ignore"
    )

    # SecretStr keeps the password out of logs and error messages.
    database_url: SecretStr
    # Browsers then send the login cookie over HTTPS only. Turn it off for plain HTTP on localhost.
    cookie_secure: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"


class TelemetrySettings(BaseSettings):
    """Separate from the main settings, so that reading evidence needs no database password."""

    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_", env_file=("../.env", ".env"), extra="ignore"
    )

    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"
