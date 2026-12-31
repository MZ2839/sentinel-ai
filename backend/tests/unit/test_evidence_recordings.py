"""Replays real recordings of the simulated company, made with `tests/recordings/record.py`.

These check that the evidence is enough to tell the faults apart. They do not diagnose anything.
"""

import re
from pathlib import Path

import pytest

from sentinel.evidence.catalogue import Metric
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.metrics import Verdict
from sentinel.evidence.recording import RecordedSource, Recording

FOLDER = Path(__file__).parents[1] / "recordings"

# Anything not listed must look usual.
EXPECTED: dict[str, dict[Metric, set[Verdict]]] = {
    "healthy": {},
    "kp-q1": {  # worker paused
        Metric.EMAIL_RATE: {Verdict.LOWER},
        Metric.EMAIL_DELAY: {Verdict.MISSING},
        Metric.QUEUE_LENGTH: {Verdict.HIGHER},
    },
    "kp-q2": {  # worker crashing on one message
        Metric.WORKER_UP: {Verdict.LOWER},
        Metric.EMAIL_RATE: {Verdict.LOWER, Verdict.MISSING},
        Metric.EMAIL_DELAY: {Verdict.MISSING},
        Metric.QUEUE_LENGTH: {Verdict.HIGHER},
    },
    "kp-q3": {  # traffic surge
        Metric.BOOKING_RATE: {Verdict.HIGHER},
        Metric.EMAIL_RATE: {Verdict.HIGHER},
        Metric.EMAIL_DELAY: {Verdict.HIGHER},
        Metric.QUEUE_LENGTH: {Verdict.HIGHER},
    },
    "kp-a1": {  # no database connection left
        Metric.BOOKING_RATE: {Verdict.LOWER},
        Metric.EMAIL_RATE: {Verdict.LOWER},
        Metric.EMAIL_DELAY: {Verdict.MISSING},
        Metric.API_ERROR_SHARE: {Verdict.HIGHER},
        Metric.API_RESPONSE_TIME: {Verdict.HIGHER},
        Metric.DATABASE_CONNECTIONS: {Verdict.HIGHER},
    },
    "kp-a2": {  # the address service is slow
        Metric.BOOKING_RATE: {Verdict.LOWER},
        Metric.EMAIL_RATE: {Verdict.LOWER},
        Metric.API_ERROR_SHARE: {Verdict.HIGHER},
        Metric.API_RESPONSE_TIME: {Verdict.HIGHER},
        Metric.ADDRESS_LOOKUP_TIME: {Verdict.HIGHER},
    },
    "kp-a3": {  # the API stops waiting too early, so it fails quickly
        Metric.BOOKING_RATE: {Verdict.LOWER},
        Metric.EMAIL_RATE: {Verdict.LOWER},
        Metric.EMAIL_DELAY: {Verdict.MISSING},
        Metric.API_ERROR_SHARE: {Verdict.HIGHER},
    },
}


def replay(name: str) -> list[EvidenceItem]:
    recording = Recording.model_validate_json((FOLDER / f"{name}.json").read_text())
    source = RecordedSource(recording)
    items = collect_all(source, Window.ending(recording.ended_at))
    assert source.misses == []
    return items


@pytest.mark.parametrize("name", EXPECTED)
def test_metrics_show_what_changed_and_nothing_else(name: str) -> None:
    metrics = dict(zip(Metric, replay(name), strict=False))
    for metric, item in metrics.items():
        allowed = EXPECTED[name].get(metric, {Verdict.USUAL})
        assert any(f"Compared with usual: {v}." in item.content for v in allowed), item.content


def logs(name: str) -> list[str]:
    return [item.content for item in replay(name)[len(Metric) :]]


def test_a_paused_worker_says_so_once() -> None:
    [paused] = [text for text in logs("kp-q1") if '"consumption_paused"' in text]
    assert "1 in 10 minutes. Before that: 0" in paused
    assert "is new" in paused


def test_a_crashing_worker_names_the_same_message_every_time() -> None:
    [failed] = [text for text in logs("kp-q2") if '"notification_failed"' in text]
    assert re.search(r"The same in the newest \d+: .*message_id=[0-9a-f-]{36}", failed)
    assert "KeyError: 'recipient_email'" in failed


def test_only_changes_and_errors_are_marked_as_unusual() -> None:
    assert not [item.headline for item in replay("healthy")[: len(Metric)] if item.unusual]
    unusual = {item.headline: item.unusual for item in replay("kp-q1")}
    assert unusual["Notifications waiting in the queue."]
    assert unusual['notifier-worker log, info: "consumption_paused"']
    assert not unusual['notifier-worker log, info: "heartbeat"']


@pytest.mark.parametrize("name", ["healthy", "kp-q3"])
def test_nothing_is_reported_as_an_error_when_nothing_failed(name: str) -> None:
    assert not [text for text in logs(name) if " log, error" in text or " log, critical" in text]


@pytest.mark.parametrize("name", EXPECTED)
def test_the_evidence_is_short_and_does_not_mention_the_simulation(name: str) -> None:
    text = "\n".join(f"{item.source_ref}\n{item.content}" for item in replay(name))
    assert not re.search(r"kp-|fault|inject|scenario|simulat", text, re.IGNORECASE)
    assert len(text) < 16_000  # about 4,000 tokens, against a limit of 60,000 for a whole run


def test_a_question_that_was_not_recorded_is_counted() -> None:
    recording = Recording.model_validate_json((FOLDER / "healthy.json").read_text())
    source = RecordedSource(recording.model_copy(update={"points": {}}))
    collect_all(source, Window.ending(recording.ended_at))
    assert len(source.misses) == 2 * len(Metric)


def test_an_old_recording_says_which_metrics_it_knows() -> None:
    """A metric that was added later is left out. "No data" would look like part of the fault."""
    new = Recording.model_validate_json((FOLDER / "healthy.json").read_text())
    old = new.model_copy(
        update={"points": {k: v for k, v in new.points.items() if "address_lookup" not in k}}
    )
    assert set(new.metrics) - set(old.metrics) == {Metric.ADDRESS_LOOKUP_TIME}
