"""Asks one of Anthropic's models. This sends evidence to another company, so it is off by default.

`ModelSettings` decides whether this may be used. Nothing here can turn itself on.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, NamedTuple

import anthropic
from anthropic import transform_schema

from sentinel.core.errors import ModelUnavailableError
from sentinel.llm.provider import ModelReply
from sentinel.llm.redaction import redact


class Price(NamedTuple):
    """US dollars for a million tokens."""

    input: Decimal
    output: Decimal


# From Anthropic's price list on 10 December 2026. A model without a price is refused, because its
# cost could not be limited. claude-haiku-5-5 costs more above 100,000 tokens, which the limit on
# tokens never allows.
PRICES: Mapping[str, Price] = {
    "claude-opus-5-6": Price(Decimal("4.00"), Decimal("20.00")),
    "claude-sonnet-5-6": Price(Decimal("2.00"), Decimal("10.00")),
    "claude-haiku-5-5": Price(Decimal("0.10"), Decimal("0.50")),
}

_A_MILLION = 1_000_000


class ClaudeProvider:
    external = True
    # The model thinks before it answers, and that counts too. An answer is about 800 tokens.
    max_output_tokens = 8_000

    def __init__(self, client: anthropic.Anthropic, model: str) -> None:
        if model not in PRICES:
            raise ValueError(f"The price of {model} is not known, so its cost cannot be limited.")
        self._price = PRICES[model]
        self._client = client
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        spent = input_tokens * self._price.input + output_tokens * self._price.output
        return spent / _A_MILLION

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        try:
            # No automatic retries. They could go past the time limit, and would not be counted.
            reply = self._client.with_options(timeout=seconds, max_retries=0).messages.create(
                model=self._model,
                max_tokens=self.max_output_tokens,
                system=redact(system),
                messages=[{"role": "user", "content": redact(prompt)}],
                output_config={
                    "effort": "medium",
                    # Limits that the API cannot enforce become hints. We check them afterwards.
                    "format": {"type": "json_schema", "schema": transform_schema(dict(schema))},
                },
            )
        except anthropic.APITimeoutError as error:
            raise ModelUnavailableError("The AI model did not answer in time.") from error
        except anthropic.NotFoundError as error:
            raise ModelUnavailableError(f"The AI model {self._model} is not available.") from error
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise ModelUnavailableError("The AI provider did not accept our key.") from error
        except anthropic.RateLimitError as error:
            raise ModelUnavailableError("The AI provider's usage limit was reached.") from error
        except anthropic.APIError as error:
            raise ModelUnavailableError("The AI model did not give a usable reply.") from error

        # A declined question and a broken answer still cost money. They become an empty answer,
        # which fails the checks and is counted like any other. The text of one is not trusted.
        usable = reply.stop_reason in {"end_turn", "max_tokens"}
        texts = [block.text for block in reply.content if block.type == "text"]
        usage = reply.usage
        cached = (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
        return ModelReply(
            texts[-1] if usable and texts else "",
            reply.stop_reason != "max_tokens",
            usage.input_tokens + cached,
            usage.output_tokens,
        )
