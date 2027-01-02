"""Application settings, read from SENTINEL_* environment variables or a .env file."""

from decimal import Decimal
from ipaddress import ip_address
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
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

    llm_provider: Literal["ollama", "anthropic"] = "ollama"
    # A second switch, so that changing the provider alone can never send evidence away.
    allow_external_models: bool = False
    anthropic_api_key: SecretStr | None = None
    ollama_url: str = "http://localhost:11434"
    llm_model: str = "ministral-3:14b"
    # Room for the question and the answer together. It costs memory on the graphics card.
    llm_context_tokens: int = Field(default=16_384, ge=4_096)
    # For one investigation. Reaching either one stops it before the next question.
    llm_max_tokens: int = Field(default=60_000, ge=1)
    llm_max_cost_usd: Decimal = Field(default=Decimal("0.25"), ge=0)

    @model_validator(mode="after")
    def external_models_must_be_allowed(self) -> Self:
        if self.llm_provider == "ollama":
            # Ollama sends prompts for models with these names to its own servers, whatever the
            # switch says, and it does not say what they cost.
            if self.llm_model.strip().lower().endswith("cloud"):
                raise ValueError(
                    "cloud models are not allowed, because evidence would leave the company"
                )
            if not _is_nearby(self.ollama_url):
                raise ValueError(
                    "SENTINEL_OLLAMA_URL has to lead to this computer or its own network,"
                    " because evidence would leave the company"
                )
            return self
        if not self.allow_external_models:
            raise ValueError(
                "this provider would send evidence to another company."
                " Set SENTINEL_ALLOW_EXTERNAL_MODELS=true to allow that"
            )
        if not (self.anthropic_api_key and self.anthropic_api_key.get_secret_value()):
            raise ValueError("SENTINEL_ANTHROPIC_API_KEY is not set")
        return self


def _is_nearby(url: str) -> bool:
    """Whether an address stays on this computer or in a private network."""
    host = urlsplit(url).hostname
    if not host:
        return False
    try:
        return ip_address(host).is_private  # this includes loopback addresses
    except ValueError:
        # A name without dots is another container or a computer in the same network.
        return "." not in host or host == "host.docker.internal"
