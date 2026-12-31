"""Judges made-up readings, because each one has to be able to go wrong in its own way."""

import re
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from sentinel.evidence.catalogue import METRICS, Metric, Service
from sentinel.evidence.sources import EventCount, LogLine, Period, Point
from sentinel.investigations.causes import Cause
from sentinel.remediation.catalogue import ACTIONS, REPAIRS, Action, is_permitted
from sentinel.remediation.checks import (
    CHECKS,
    SETTLING_TIME,
    STEP,
    TIME_LIMIT,
    first_check,
    measure,
)

REPAIRED_AT = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
NOW = REPAIRED_AT + first_check(Action.RESUME_WORKER)
SENDING = [9.0, 9.0, 9.0, 9.0]
DRAINING = [200.0, 100.0, 30.0, 4.0]


class Readings:
    """Gives prepared readings, 15 seconds apart. None is a gap."""

    def __init__(self, queue: list[float | None], emails: list[float | None]) -> None:
        self.given: dict[Metric, list[float | None]] = {
            Metric.QUEUE_LENGTH: queue,
            Metric.EMAIL_RATE: emails,
        }
        self.periods: list[Period] = []

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        self.periods.append(period)
        times = [period.start + STEP * n for n in range(len(self.given[metric]))]
        return [
            Point(t, v) for t, v in zip(times, self.given[metric], strict=True) if v is not None
        ]

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        raise AssertionError("Logs say what a program believes, so they are not used here.")

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        raise AssertionError("Logs say what a program believes, so they are not used here.")


def failed(queue: list[float | None], emails: list[float | None], now: datetime = NOW) -> list[str]:
    results = measure(Readings(queue, emails), Action.RESUME_WORKER, REPAIRED_AT, now)
    assert len(results) == 2
    return [result.check_key for result in results if not result.passed]


@pytest.mark.parametrize(
    "queue",
    [
        DRAINING,
        [900.0, 800.0, 700.0, 600.0],  # still long, but draining
        [0.0, 2.0, 1.0, 3.0],  # normal, going up and down by a few
    ],
)
def test_a_repair_that_worked(queue: list[float | None]) -> None:
    assert failed(queue, [*SENDING]) == []


@pytest.mark.parametrize(
    ("queue", "emails", "expected"),
    [
        ([100.0, 130.0, 160.0, 190.0], [0.0, 0.0, 0.0, 0.0], ["queue_drains", "emails_are_sent"]),
        ([100.0, 130.0, 160.0, 190.0], [*SENDING], ["queue_drains"]),
        ([100.0, 100.0, 100.0, 100.0], [*SENDING], ["queue_drains"]),
        # Draining and then stuck: one good stretch is not enough.
        ([200.0, 100.0, 50.0, 60.0], [*SENDING], ["queue_drains"]),
        # A queue can also become shorter because messages were thrown away.
        ([*DRAINING], [9.0, 9.0, 9.0, 0.0], ["emails_are_sent"]),
        ([], [], ["queue_drains", "emails_are_sent"]),
        ([*DRAINING], [9.0, 9.0, 9.0], ["emails_are_sent"]),
        ([*DRAINING], [9.0, 9.0, None, 9.0], ["emails_are_sent"]),
    ],
)
def test_a_repair_that_did_not_work_or_cannot_be_judged(
    queue: list[float | None], emails: list[float | None], expected: list[str]
) -> None:
    assert failed(queue, emails) == expected


def test_only_the_newest_readings_count() -> None:
    later = NOW + STEP * 2
    assert failed([50.0, 80.0, *DRAINING], [0.0, 0.0, *SENDING], later) == []
    assert failed([*DRAINING, 40.0, 80.0], [*SENDING, 9.0, 9.0], later) == ["queue_drains"]


def test_a_gap_before_or_after_the_readings_is_not_hidden() -> None:
    # Five readings were due and the last one is missing, so what is happening now is not known.
    assert failed([*DRAINING, None], [*SENDING, 9.0], NOW + STEP) == ["queue_drains"]
    assert failed([200.0, None, 100.0, 30.0, 4.0], [*SENDING, 9.0], NOW + STEP) == ["queue_drains"]


def test_nothing_from_before_the_repair_is_used() -> None:
    source = Readings([*DRAINING], [*SENDING])
    measure(source, Action.RESUME_WORKER, REPAIRED_AT, NOW)
    # The rates look back 30 seconds, so the first reading must be at least that much later.
    assert {period.start for period in source.periods} == {REPAIRED_AT + timedelta(seconds=30)}


@pytest.mark.parametrize("action", Action)
def test_no_measurement_can_include_the_time_before_the_repair(action: Action) -> None:
    for check in CHECKS[action]:
        for seconds in re.findall(r"\[(\d+)([sm])\]", METRICS[check.metric].query):
            looks_back = timedelta(seconds=int(seconds[0]) * {"s": 1, "m": 60}[seconds[1]])
            assert SETTLING_TIME[action] >= looks_back, check.key
    assert first_check(action) < TIME_LIMIT


BOOKING = [2.0, 1.8, 2.1, 1.9]
NONE_FAIL = [0.0, 0.0, 0.0, 0.0]
QUICK = [0.03, 0.02, 0.03, 0.03]


@pytest.mark.parametrize("action", [Action.RESTART_API, Action.ROLL_BACK_CONFIGURATION])
@pytest.mark.parametrize(
    ("bookings", "failures", "times", "expected"),
    [
        (BOOKING, NONE_FAIL, QUICK, []),
        # Failing at once is quick, and is no repair.
        ([0.0] * 4, [1.0] * 4, QUICK, ["bookings_are_made", "requests_succeed"]),
        (BOOKING, NONE_FAIL, [3.0, 3.0, 3.0, 3.0], ["requests_are_quick"]),
        (BOOKING, [0.0, 0.0, 0.0, 0.4], QUICK, ["requests_succeed"]),  # it came back
        # With no requests there is no share that failed, which must not count as none.
        (BOOKING, [float("nan")] * 4, QUICK, ["requests_succeed"]),
        ([], [], [], ["bookings_are_made", "requests_succeed", "requests_are_quick"]),
    ],
)
def test_the_api_has_to_take_bookings_quickly_and_without_failures(
    action: Action,
    bookings: list[float | None],
    failures: list[float | None],
    times: list[float | None],
    expected: list[str],
) -> None:
    source = Readings([], [])
    source.given |= {
        Metric.BOOKING_RATE: bookings,
        Metric.API_ERROR_SHARE: failures,
        Metric.API_RESPONSE_TIME: times,
    }
    results = measure(source, action, REPAIRED_AT, REPAIRED_AT + first_check(action))
    assert [result.check_key for result in results if not result.passed] == expected


def test_every_repair_can_be_explained_and_measured() -> None:
    assert set(ACTIONS) == set(CHECKS) == set(Action)
    assert set(REPAIRS.values()) == set(Action)
    assert all(CHECKS.values())


def test_the_catalogue_agrees_with_the_known_answers() -> None:
    files = (Path(__file__).parents[3] / "scenarios").glob("kp-*.toml")
    answers = [tomllib.loads(file.read_text())["answer"] for file in files]
    known = {answer["cause_code"]: answer["remediation"] for answer in answers}
    assert known
    for cause, action in REPAIRS.items():
        assert known[cause] == action


@pytest.mark.parametrize(
    ("action", "target", "parameters", "permitted"),
    [
        ("resume_worker", "notifier-worker", {}, True),
        ("resume_worker", "parcels-api", {}, False),
        ("resume_worker", "notifier-worker", {"force": True}, False),
        ("restart_api", "parcels-api", {}, True),
        ("restart_api", "notifier-worker", {}, False),
        ("roll_back_configuration", "parcels-api", {}, True),
        ("roll_back_configuration", "parcels-api", {"version": 1}, False),
        ("restart_everything", "notifier-worker", {}, False),
    ],
)
def test_only_the_exact_repair_is_permitted(
    action: str, target: str, parameters: dict[str, bool], permitted: bool
) -> None:
    assert is_permitted(action, target, parameters) is permitted


def test_the_model_cannot_name_a_repair() -> None:
    """Causes and actions are separate lists, so an answer from the model is never an action."""
    assert not set(Cause) & set(Action)
