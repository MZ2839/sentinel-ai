"""Decides whether an answer is right, and what a set of answers is worth. No model is used."""

from collections.abc import Sequence
from enum import StrEnum
from math import comb, sqrt
from typing import NamedTuple

from pydantic import BaseModel

from evals.cases import Label
from sentinel.investigations.causes import Cause
from sentinel.investigations.diagnosis import Answer, Outcome

_95_PERCENT = 1.96


class Configuration(StrEnum):
    RULES = "rules"
    NO_RUNBOOKS = "no-runbooks"
    FULL = "full"
    RULES_FIRST = "rules-first"  # nobody is asked for this one. See rules_first().


ASKED = (Configuration.RULES, Configuration.NO_RUNBOOKS, Configuration.FULL)


class Run(BaseModel):
    """One answer to one case."""

    configuration: Configuration
    case: str
    repeat: int
    cause: Cause | None  # None when the model gave no answer that passed the checks
    outcome: Outcome | None
    right: bool
    misses: int  # evidence that was asked for and is not in the recording
    answer: Answer | None = None  # everything the model said, for studying mistakes
    refused: list[str] = []
    input_tokens: int = 0
    output_tokens: int = 0
    milliseconds: int = 0
    cost_usd: float = 0

    @property
    def harmful(self) -> bool:
        """Wrong, and with enough behind it that a person may be asked to act on it."""
        return not self.right and self.outcome is Outcome.SUPPORTED


def rules_first(runs: Sequence[Run]) -> list[Run]:
    """What `full` would have scored if it were asked only when no rule fits.

    The model does not know what the rules said, so its answers would have been the same.
    """
    by_rules = {
        (run.case, run.repeat): run for run in runs if run.configuration is Configuration.RULES
    }
    chosen: list[Run] = []
    for run in runs:
        rule = by_rules.get((run.case, run.repeat))
        if run.configuration is Configuration.FULL and rule:
            answer = run if rule.cause is Cause.UNKNOWN else rule
            chosen.append(answer.model_copy(update={"configuration": Configuration.RULES_FIRST}))
    return chosen


def is_right(label: Label, cause: Cause | None, outcome: Outcome | None) -> bool:
    if cause is None:
        return False  # no answer helps nobody, even when nothing is wrong
    if cause == label.cause or cause in label.also_accept:
        return True
    return label.cause == "none" and outcome is not Outcome.SUPPORTED


class Score(NamedTuple):
    right: int
    cases: int

    @property
    def interval(self) -> tuple[float, float]:
        """Wilson's 95% interval. It is still sensible for few cases and for 0% or 100%."""
        n, share, z = self.cases, self.right / self.cases, _95_PERCENT
        middle = share + z * z / (2 * n)
        spread = z * sqrt(share * (1 - share) / n + z * z / (4 * n * n))
        return (middle - spread) / (1 + z * z / n), (middle + spread) / (1 + z * z / n)

    def __str__(self) -> str:
        return f"{self.right} of {self.cases}"


def right_cases(runs: Sequence[Run]) -> dict[str, bool]:
    """A case is right if most of its repeats are.

    Repeats of one case are nearly copies of each other. Counting each as a new case would make
    the results look more certain than they are.
    """
    answers: dict[str, list[bool]] = {}
    for run in runs:
        answers.setdefault(run.case, []).append(run.right)
    return {case: sum(right) * 2 > len(right) for case, right in answers.items()}


def score(right: dict[str, bool], cases: set[str]) -> Score:
    return Score(sum(right[case] for case in cases), len(cases))


class Comparison(NamedTuple):
    """Two configurations on the same cases. Only the cases on which they differ say anything."""

    only_first: int
    only_second: int

    @property
    def p_value(self) -> float:
        """How often a difference this large would happen by chance (exact McNemar test)."""
        n = self.only_first + self.only_second
        tail = sum(comb(n, k) for k in range(min(self) + 1)) / 2**n
        return min(1.0, 2 * tail)


def compare(first: dict[str, bool], second: dict[str, bool]) -> Comparison:
    return Comparison(
        sum(first[case] and not second[case] for case in first),
        sum(second[case] and not first[case] for case in first),
    )
