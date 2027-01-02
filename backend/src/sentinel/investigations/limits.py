"""Stops an investigation before it takes too long or costs too much.

Every limit is checked before a question is asked, with the most that the question could use.
Checking afterwards would only report money that is already spent.
"""

from collections.abc import Callable
from decimal import Decimal
from typing import NamedTuple

from sentinel.core.errors import LimitReachedError
from sentinel.llm.provider import ModelProvider, ModelReply

# Too little time for any answer, so asking again would only waste it.
MIN_SECONDS = 5.0
# The prompts for the ten development cases have about 2.7 characters in a token, measured with
# ministral-3. Two is pessimistic on purpose, because every model counts differently. Bytes are
# counted and not characters, because one sign of another script or an emoji can need several
# tokens, and it has several bytes. Once a question is answered, its real size is what counts.
BYTES_PER_TOKEN = 2


class Limits(NamedTuple):
    questions: int = 3
    tokens: int = 60_000
    cost_usd: Decimal = Decimal("0.25")


DEFAULT_LIMITS = Limits()


class Spending:
    """What one investigation has used, and whether it may ask one more question."""

    def __init__(
        self, model: ModelProvider, limits: Limits, seconds_left: Callable[[], float]
    ) -> None:
        self._model = model
        self._limits = limits
        self._seconds_left = seconds_left
        self._tokens = 0
        self._cost = Decimal(0)
        self._at_most = Decimal(0)

    def allow(self, *texts: str) -> float:
        """Return the seconds that a question with these texts may take, or refuse it."""
        seconds = self._seconds_left()
        if seconds < MIN_SECONDS:
            raise LimitReachedError("time")
        asked = sum(len(text.encode()) for text in texts) // BYTES_PER_TOKEN
        answered = self._model.max_output_tokens
        if self._tokens + asked + answered > self._limits.tokens:
            raise LimitReachedError("tokens")
        if self._cost + self._model.cost_usd(asked, answered) > self._limits.cost_usd:
            raise LimitReachedError("cost")
        self._at_most = self._model.cost_usd(asked, answered)
        return seconds

    def unanswered(self) -> Decimal:
        """Return the most that the last question can have cost. Nobody said what it did cost."""
        return self._at_most

    def add(self, reply: ModelReply) -> Decimal:
        """Count an answer, also one that is about to be refused. Return what it cost."""
        cost = self._model.cost_usd(reply.input_tokens, reply.output_tokens)
        self._tokens += reply.input_tokens + reply.output_tokens
        self._cost += cost
        return cost
