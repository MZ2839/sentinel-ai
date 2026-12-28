"""Application settings, read from SENTINEL_* environment variables or a .env file."""

from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_FROM_ENVIRONMENT = SettingsConfigDict(
    env_prefix="SENTINEL_",
    env_file=("../.env", ".env"),
    extra="ignore",
    # An error about a setting would otherwise repeat its value, and some of them are secret.
    hide_input_in_errors=True,
)


class Settings(BaseSettings):
    model_config = _FROM_ENVIRONMENT

    # SecretStr keeps the password out of logs and error messages.
    database_url: SecretStr
    # Browsers then send the login cookie over HTTPS only. Turn it off for plain HTTP on localhost.
    cookie_secure: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"


class TelemetrySettings(BaseSettings):
    """Separate from the main settings, so that reading evidence needs no database password."""

    model_config = _FROM_ENVIRONMENT

    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"


class OperationsSettings(BaseSettings):
    """How the worker asks for repairs. The API has no token, so it cannot carry one out."""

    model_config = _FROM_ENVIRONMENT

    ops_url: str = "http://localhost:8200"
    ops_token: SecretStr = Field(min_length=32)


class ModelSettings(BaseSettings):
    model_config = _FROM_ENVIRONMENT

    ollama_url: str = "http://localhost:11434"
    llm_model: str = "ministral-3:14b"
    # Room for the question and the answer together. It costs memory on the graphics card.
    llm_context_tokens: int = Field(default=16_384, ge=4_096)

    @field_validator("llm_model")
    @classmethod
    def must_run_on_this_computer(cls, name: str) -> str:
        # Ollama sends prompts for models with these names to its own servers.
        if name.endswith("cloud"):
            raise ValueError(
                "cloud models are not allowed, because evidence would leave the company"
            )
        return name
