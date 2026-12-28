"""A stand-in for a model that gives prepared answers, so that tests need no model."""

from collections.abc import Mapping
from typing import Any

from sentinel.llm.provider import ModelReply


class ScriptedModel:
    """Gives each prepared answer once, in order. An error is raised in place of an answer."""

    model = "scripted"

    def __init__(self, *answers: str | ModelReply | Exception) -> None:
        self._answers = list(answers)
        self.prompts: list[str] = []

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        self.prompts.append(prompt)
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return ModelReply(answer, True, 100, 10) if isinstance(answer, str) else answer
