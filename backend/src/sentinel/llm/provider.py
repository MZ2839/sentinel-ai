"""Asks a language model a question. Whatever comes back is untrusted text.

A provider does not check the answer. The caller does, because only the caller knows what a good
answer is, and because the cost of a refused answer has to be counted too.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, NamedTuple, Protocol

import httpx2
from pydantic import BaseModel, ValidationError

from sentinel.core.errors import ModelUnavailableError

MAX_ANSWER_TOKENS = 1_500


class ModelReply(NamedTuple):
    text: str
    finished: bool  # False when the model ran out of room partway through its answer
    input_tokens: int
    output_tokens: int


class ModelProvider(Protocol):
    @property
    def model(self) -> str: ...

    @property
    def external(self) -> bool:
        """Whether asking sends evidence to another company."""
        ...

    @property
    def max_output_tokens(self) -> int: ...

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal: ...

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        """Ask once. Raise ModelUnavailableError if there is no reply within `seconds`."""
        ...


class OllamaProvider:
    """A model on this computer.

    This uses Ollama's own API. Its OpenAI-compatible one cannot set the context size, and the
    default on a card with less than 24 GB is only 4,096 tokens.
    """

    external = False
    max_output_tokens = MAX_ANSWER_TOKENS

    def __init__(self, client: httpx2.Client, model: str, context_tokens: int) -> None:
        self._client = client
        self._model = model
        self._context_tokens = context_tokens

    @property
    def model(self) -> str:
        return self._model

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        return Decimal(0)  # only electricity, which is not counted

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        body = {
            "model": self._model,
            "stream": False,
            "format": schema,
            # Refuse a question that is too long. Losing part of the evidence would be hidden.
            "truncate": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {
                "num_ctx": self._context_tokens,
                "num_predict": MAX_ANSWER_TOKENS,
                # The most likely answer every time, so that a result can be repeated.
                "temperature": 0,
                "seed": 0,
            },
        }
        try:
            response = self._client.post(
                "/api/chat", json=body, timeout=httpx2.Timeout(seconds, connect=5)
            )
            if response.status_code == 404:
                raise ModelUnavailableError(f"The AI model {self._model} is not installed.")
            reply = _ChatReply.model_validate(response.raise_for_status().json())
        except httpx2.TimeoutException as error:
            raise ModelUnavailableError("The AI model did not answer in time.") from error
        except (httpx2.HTTPError, ValidationError, ValueError) as error:
            # The cause is kept for our own logs. The message may be shown to a person.
            raise ModelUnavailableError("The AI model did not give a usable reply.") from error
        return ModelReply(
            reply.message.content,
            reply.done_reason == "stop",
            reply.prompt_eval_count,
            reply.eval_count,
        )


class _Message(BaseModel):
    content: str


class _ChatReply(BaseModel):
    message: _Message
    done_reason: str
    prompt_eval_count: int = 0
    eval_count: int = 0
