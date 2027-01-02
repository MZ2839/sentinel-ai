"""Turns the settings into a model that can be asked."""

from collections.abc import Generator
from contextlib import contextmanager

import anthropic
import httpx2

from sentinel.core.config import ModelSettings
from sentinel.llm.claude import ClaudeProvider
from sentinel.llm.provider import ModelProvider, OllamaProvider


@contextmanager
def open_model(settings: ModelSettings) -> Generator[ModelProvider]:
    """Changing the provider is a setting. Whether it is allowed was checked with the settings."""
    if settings.llm_provider == "anthropic" and settings.anthropic_api_key:
        with anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value()) as client:
            yield ClaudeProvider(client, settings.llm_model)
    else:
        with httpx2.Client(base_url=settings.ollama_url) as client:
            yield OllamaProvider(client, settings.llm_model, settings.llm_context_tokens)
