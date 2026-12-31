"""Measures whether a repair worked. Neither the model nor the repair's own reply is asked.

Everything here depends only on the time and the readings. It can therefore be repeated safely, and
goes on where it was if the worker restarts.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from itertools import pairwise
from typing import NamedTuple

from sentinel.evidence.catalogue import Metric
from sentinel.evidence.sources import STEP_SECONDS, EvidenceSource, Period, Point
from sentinel.remediation.catalogue import Action

# The rates in the catalogue look back 30 seconds. Before then they would include the fault.
SETTLING_TIME = timedelta(seconds=30)
# One good reading can be luck, so several in a row are needed.
READINGS = 4
STEP = timedelta(seconds=STEP_SECONDS)
FIRST_CHECK = SETTLING_TIME + STEP * (READINGS - 1)
TIME_LIMIT = timedelta(minutes=4)

SHORT_QUEUE = 10


class Check(NamedTuple):
    key: str
    title: str  # for people
    metric: Metric
    holds: Callable[[Sequence[float]], bool]


class Result(NamedTuple):
    check_key: str
    observed: list[float]
    passed: bool


def _drains(readings: Sequence[float]) -> bool:
    """Lower each time, or already short. A short queue goes up and down by a few."""
    return all(now < before or now <= SHORT_QUEUE for before, now in pairwise(readings))


def _never_stops(readings: Sequence[float]) -> bool:
    return all(reading > 0 for reading in readings)


CHECKS: Mapping[Action, tuple[Check, ...]] = {
    Action.RESUME_WORKER: (
        Check("queue_drains", "The queue is short or shrinking", Metric.QUEUE_LENGTH, _drains),
        Check("emails_are_sent", "Emails are being sent", Metric.EMAIL_RATE, _never_stops),
    ),
}


def measure(
    source: EvidenceSource, action: Action, repaired_at: datetime, now: datetime
) -> list[Result]:
    """Judge the newest readings since the repair. A missing reading never counts as a good one."""
    period = Period(repaired_at + SETTLING_TIME, now)
    results: list[Result] = []
    for check in CHECKS[action]:
        newest = source.metric(check.metric, period)[-READINGS:]
        values = [point.value for point in newest]
        results.append(Result(check.key, values, _complete(newest, now) and check.holds(values)))
    return results


def nothing_measured(action: Action) -> list[Result]:
    """For when time ran out and there is nothing to judge."""
    return [Result(check.key, [], False) for check in CHECKS[action]]


def _complete(newest: Sequence[Point], now: datetime) -> bool:
    """Enough readings, with no gap between them or at the end."""
    return len(newest) == READINGS and newest[0].at > now - STEP * READINGS
