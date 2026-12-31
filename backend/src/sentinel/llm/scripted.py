"""A stand-in for a model that gives prepared answers, so that tests need no model."""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from sentinel.llm.provider import ModelReply


class ScriptedModel:
    """Gives each prepared answer once, in order. An error is raised in place of an answer."""

    model = "scripted"
    external = False
    max_output_tokens = 1_500

    def __init__(self, *answers: str | ModelReply | Exception) -> None:
        self._answers = list(answers)
        self.prompts: list[str] = []

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        return Decimal(0)

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        self.prompts.append(prompt)
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return ModelReply(answer, True, 100, 10) if isinstance(answer, str) else answer
