"""Each limit has to stop an investigation before the question that could go past it."""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest

from sentinel.core.errors import LimitReachedError, ModelUnavailableError
from sentinel.evidence.items import EvidenceItem, EvidenceKind
from sentinel.investigations.diagnosis import SYSTEM_PROMPT, Answer, Attempt, build_prompt, diagnose
from sentinel.investigations.limits import BYTES_PER_TOKEN, MIN_SECONDS, Limits, Spending
from sentinel.llm.provider import ModelReply

ITEMS = [EvidenceItem(EvidenceKind.METRIC, "query", "The queue is long.", unusual=True)]


class Expensive:
    """Never gives a usable answer. A token costs a cent, so the sums are easy to follow."""

    model = "expensive"
    external = True
    max_output_tokens = 100

    def __init__(self, input_tokens: int = 1_000, output_tokens: int = 50) -> None:
        self.asked = 0
        self._reply = ModelReply("nonsense", True, input_tokens, output_tokens)

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens + output_tokens) * Decimal("0.01")

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        self.asked += 1
        return self._reply


def ask(
    model: Expensive, limits: Limits, *, seconds: float = 60
) -> tuple[Answer | None, list[Attempt]]:
    attempts: list[Attempt] = []
    return diagnose(model, "No emails.", ITEMS, lambda: seconds, attempts.append, limits), attempts


PLENTY = Limits(questions=5, tokens=1_000_000, cost_usd=Decimal(1_000_000))


class Silent(Expensive):
    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        raise ModelUnavailableError("The AI model did not answer in time.")


def test_a_question_without_an_answer_is_recorded_with_the_most_it_can_have_cost() -> None:
    """Whoever was asked may still send a bill."""
    attempts: list[Attempt] = []
    with pytest.raises(ModelUnavailableError):
        diagnose(Silent(), "No emails.", ITEMS, lambda: 60, attempts.append, PLENTY)
    [attempt] = attempts
    assert attempt.refused == "The AI model did not answer in time."
    assert attempt.cost_usd > Decimal("0.01") * Silent.max_output_tokens
    assert (attempt.input_tokens, attempt.output_tokens) == (0, 0)  # nobody told us


def test_text_in_any_script_is_counted_generously() -> None:
    """One sign in many languages is a token of its own, and an emoji can be three."""
    spending = Spending(Expensive(), PLENTY._replace(tokens=100 + 400), lambda: 60)
    spending.allow("a" * 800)
    with pytest.raises(LimitReachedError):
        spending.allow("\U0001f4e6" * 400)


def test_the_limit_on_questions_ends_with_no_answer() -> None:
    model = Expensive()
    found, attempts = ask(model, PLENTY._replace(questions=2))
    assert (found, len(attempts), model.asked) == (None, 2, 2)


@pytest.mark.parametrize(
    ("limits", "seconds", "reason"),
    [
        (PLENTY, MIN_SECONDS - 1, "time"),
        (PLENTY._replace(tokens=100), 60, "tokens"),
        (PLENTY._replace(cost_usd=Decimal("0.99")), 60, "cost"),
    ],
)
def test_a_question_that_could_go_past_a_limit_is_never_asked(
    limits: Limits, seconds: float, reason: str
) -> None:
    model = Expensive()
    with pytest.raises(LimitReachedError, match=f"its limit on {reason}"):
        ask(model, limits, seconds=seconds)
    assert model.asked == 0


@pytest.mark.parametrize(
    ("limits", "reason"),
    [
        (PLENTY._replace(tokens=6_000), "tokens"),
        (PLENTY._replace(cost_usd=Decimal(60)), "cost"),
    ],
)
def test_what_was_used_counts_towards_the_next_question(limits: Limits, reason: str) -> None:
    model = Expensive(input_tokens=5_000)
    with pytest.raises(LimitReachedError, match=f"its limit on {reason}"):
        ask(model, limits)
    assert model.asked == 1  # the first was allowed, and paid for


def test_the_whole_answer_is_assumed_before_it_is_known() -> None:
    model = Expensive()
    text = "x" * (900 * BYTES_PER_TOKEN)
    exactly = Limits(questions=1, tokens=1_000, cost_usd=Decimal(10))
    assert Spending(model, exactly, lambda: 60).allow(text) == 60
    for limits in (exactly._replace(tokens=999), exactly._replace(cost_usd=Decimal("9.99"))):
        with pytest.raises(LimitReachedError):
            Spending(model, limits, lambda: 60).allow(text)


def test_everything_that_is_sent_is_counted_beforehand() -> None:
    model = Expensive()
    prompt = build_prompt("No emails.", ITEMS)
    asked = len(SYSTEM_PROMPT + prompt) // BYTES_PER_TOKEN
    exactly = PLENTY._replace(questions=1, tokens=asked + model.max_output_tokens)
    assert ask(model, exactly)[0] is None  # allowed, and the answer was refused
    with pytest.raises(LimitReachedError):
        ask(model, exactly._replace(tokens=exactly.tokens - 1))


def test_a_correction_is_counted_beforehand_too() -> None:
    model = Expensive(input_tokens=0, output_tokens=0)
    first = len(SYSTEM_PROMPT + build_prompt("No emails.", ITEMS)) // BYTES_PER_TOKEN
    limits = PLENTY._replace(tokens=first + model.max_output_tokens)
    with pytest.raises(LimitReachedError):
        ask(model, limits)
    assert model.asked == 1


def test_every_answer_is_recorded_with_its_cost() -> None:
    _, attempts = ask(Expensive(), PLENTY._replace(questions=1))
    assert [attempt.cost_usd for attempt in attempts] == [Decimal("10.50")]
