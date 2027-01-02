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

# Rates look back, and until this much later they would still include the fault. Those about the
# worker look back 30 seconds. Those about the API look back a minute, and it needs some seconds
# to restart or to read its settings.
SETTLING_TIME: Mapping[Action, timedelta] = {
    Action.RESUME_WORKER: timedelta(seconds=30),
    Action.RESTART_API: timedelta(seconds=75),
    Action.ROLL_BACK_CONFIGURATION: timedelta(seconds=75),
}
# One good reading can be luck, so several in a row are needed.
READINGS = 4
STEP = timedelta(seconds=STEP_SECONDS)
TIME_LIMIT = timedelta(minutes=4)

SHORT_QUEUE = 10
# Healthy requests need a few hundredths of a second, and almost none of them fails.
QUICK_SECONDS = 1
FEW_FAILURES = 0.02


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


def _below(limit: float) -> Callable[[Sequence[float]], bool]:
    return lambda readings: all(reading < limit for reading in readings)


# An API that fails quickly is not healthy, and neither is one that nobody can reach. All three
# are needed.
_API_WORKS = (
    Check("bookings_are_made", "Parcels are being booked", Metric.BOOKING_RATE, _never_stops),
    Check(
        "requests_succeed",
        "Almost no request fails",
        Metric.API_ERROR_SHARE,
        _below(FEW_FAILURES),
    ),
    Check(
        "requests_are_quick",
        "Requests take less than a second",
        Metric.API_RESPONSE_TIME,
        _below(QUICK_SECONDS),
    ),
)

CHECKS: Mapping[Action, tuple[Check, ...]] = {
    Action.RESUME_WORKER: (
        Check("queue_drains", "The queue is short or shrinking", Metric.QUEUE_LENGTH, _drains),
        Check("emails_are_sent", "Emails are being sent", Metric.EMAIL_RATE, _never_stops),
    ),
    Action.RESTART_API: _API_WORKS,
    Action.ROLL_BACK_CONFIGURATION: _API_WORKS,
}
TITLES = {check.key: check.title for checks in CHECKS.values() for check in checks}


def first_check(action: Action) -> timedelta:
    """How long after a repair there can be enough readings to judge it."""
    return SETTLING_TIME[action] + STEP * (READINGS - 1)


def measure(
    source: EvidenceSource, action: Action, repaired_at: datetime, now: datetime
) -> list[Result]:
    """Judge the newest readings since the repair. A missing reading never counts as a good one."""
    period = Period(repaired_at + SETTLING_TIME[action], now)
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
