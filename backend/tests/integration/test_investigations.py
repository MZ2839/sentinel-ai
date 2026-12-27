"""Runs investigations against recordings, so nothing but the database is needed."""

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from threading import Barrier, Thread
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.auth.permissions import Role
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, EvidenceSourceError, VersionConflictError
from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.items import EvidenceItem, EvidenceKind, Window
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.evidence.sources import EventCount, EvidenceSource, Period, Point
from sentinel.incidents.models import Incident
from sentinel.incidents.state_machine import SYSTEM
from sentinel.investigations import run as run_module
from sentinel.investigations.models import EndReason, Investigation
from sentinel.investigations.run import run_next
from sentinel.investigations.service import (
    TIME_LIMIT,
    claim_next,
    complete,
    fail_interrupted,
    start_investigation,
)
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.service import load_runbooks

pytestmark = pytest.mark.integration

ROOT = Path(__file__).parents[3]
RECORDING = Recording.model_validate_json(
    (ROOT / "backend" / "tests" / "recordings" / "kp-q1.json").read_text()
)
URL = "/api/v1/incidents"


def report(client: TestClient) -> str:
    body = {"title": "Booking emails are not arriving", "description": "Bookings work."}
    return client.post(URL, json=body).json()["id"]


def start(client: TestClient, incident_id: str) -> dict[str, Any]:
    response = client.post(f"{URL}/{incident_id}/investigations")
    assert response.status_code == 202, response.text
    return response.json()


def read(client: TestClient, investigation: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"/api/v1/investigations/{investigation['id']}").json()


def run(sessions: sessionmaker[Session], source: RecordedSource | None = None) -> bool:
    return run_next(sessions, source or RecordedSource(RECORDING), lambda: RECORDING.ended_at)


def test_an_investigation_from_start_to_stored_evidence(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as session:
        load_runbooks(session, read_folder(ROOT / "knowledge"))
    incident_id = report(client)
    queued = start(client, incident_id)
    assert (queued["status"], queued["requester"]["name"]) == ("queued", "Operator")
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "investigating"

    assert run(session_factory)
    assert not run(session_factory)  # the queue is empty again

    result = read(client, queued)
    assert (result["status"], result["end_reason"]) == ("completed", None)
    evidence = result["evidence"]
    assert [item["label"] for item in evidence] == [f"E{n + 1}" for n in range(len(evidence))]
    assert list(dict.fromkeys(item["kind"] for item in evidence)) == ["metric", "log", "runbook"]
    [paused] = [item for item in evidence if '"consumption_paused"' in item["content"]]
    assert paused["unusual"]
    assert any("Runbook: notifier-pausing, version 2" in item["source_ref"] for item in evidence)

    events = client.get(f"{URL}/{incident_id}/events").json()
    assert [(event["event_type"], event["actor"]) for event in events] == [
        ("created", "operator"),
        ("status_changed", "operator"),
        ("investigation_started", "operator"),
        ("investigation_finished", "system"),
    ]
    assert events[-1]["payload"]["investigation_id"] == queued["id"]


def test_only_one_can_be_active_for_each_incident(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    first = start(client, incident_id)
    second = client.post(f"{URL}/{incident_id}/investigations")
    assert second.status_code == 409
    assert "is already being investigated" in second.json()["error"]["message"]
    start(client, report(client))  # another incident is not affected

    run(session_factory)
    again = start(client, incident_id)
    listed = client.get(f"{URL}/{incident_id}/investigations").json()
    assert [item["id"] for item in listed] == [again["id"], first["id"]]


def test_people_who_start_at_the_same_moment_get_one_investigation(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = UUID(report(client))
    together = Barrier(2)
    results: list[str] = []

    def press() -> None:
        with session_factory() as session:
            session.get(Incident, incident_id)  # both read it before either one saves
            together.wait(timeout=5)
            try:
                start_investigation(session, incident_id, SYSTEM)
                results.append("started")
            except (ConflictError, VersionConflictError):
                results.append("refused")

    threads = [Thread(target=press) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(results) == ["refused", "started"]


def test_a_closed_incident_cannot_be_investigated(client: TestClient) -> None:
    incident_id = report(client)
    client.post(f"{URL}/{incident_id}/transitions", json={"status": "closed", "version": 1})
    response = client.post(f"{URL}/{incident_id}/investigations")
    assert (response.status_code, response.json()["error"]["code"]) == (409, "invalid_transition")
    assert client.get(f"{URL}/{incident_id}/investigations").json() == []


def test_a_viewer_can_read_the_evidence(
    client: TestClient,
    sign_in: Callable[[Role], TestClient],
    session_factory: sessionmaker[Session],
) -> None:
    investigation = start(client, report(client))
    run(session_factory)
    assert read(sign_in(Role.VIEWER), investigation)["evidence"]


class BrokenSource(RecordedSource):
    """Answers about metrics, then fails when asked about logs."""

    def __init__(self, error: Exception) -> None:
        super().__init__(RECORDING)
        self._error = error

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        raise self._error


@pytest.mark.parametrize(
    ("error", "reason", "detail"),
    [
        (
            EvidenceSourceError("loki did not give a usable reply."),
            "evidence_source_unavailable",
            "loki did not give a usable reply.",
        ),
        (RuntimeError("password=hunter2"), "internal_error", "Something went wrong. See the logs."),
    ],
)
def test_a_failure_keeps_no_evidence_and_can_be_tried_again(
    client: TestClient,
    session_factory: sessionmaker[Session],
    error: Exception,
    reason: str,
    detail: str,
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    assert run(session_factory, BrokenSource(error))
    result = read(client, investigation)
    assert (result["status"], result["end_reason"], result["detail"]) == ("failed", reason, detail)
    assert result["evidence"] == []
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "investigating"

    again = start(client, incident_id)
    run(session_factory)
    assert read(client, again)["status"] == "completed"


def test_evidence_that_cannot_be_saved_fails_at_once(
    client: TestClient, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused_by_postgresql(_source: EvidenceSource, _window: Window) -> list[EvidenceItem]:
        return [EvidenceItem(EvidenceKind.LOG, "Loki", "a NUL character: \x00")]

    monkeypatch.setattr(run_module, "collect_all", refused_by_postgresql)
    incident_id = report(client)
    investigation = start(client, incident_id)
    assert run(session_factory)  # raising would look to the worker like a lost database
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.INTERNAL_ERROR)
    assert result["evidence"] == []
    start(client, incident_id)


def test_no_database_connection_is_held_while_waiting_for_telemetry(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    start(client, report(client))
    engine = session_factory.kw["bind"]
    in_use: list[int] = []

    class Watching(RecordedSource):
        def metric(self, metric: Metric, period: Period) -> list[Point]:
            in_use.append(engine.pool.checkedout())
            return super().metric(metric, period)

    run(session_factory, Watching(RECORDING))
    assert in_use
    assert set(in_use) == {0}


def test_two_workers_never_take_the_same_investigation(
    client: TestClient, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    first, second = start(client, report(client)), start(client, report(client))
    with engine.connect() as other_worker:
        # Another worker has locked the oldest one and has not saved yet.
        lock = text("SELECT id FROM investigations ORDER BY created_at LIMIT 1 FOR UPDATE")
        assert str(other_worker.execute(lock).scalar_one()) == first["id"]
        with session_factory() as session:
            job = claim_next(session, utc_now())
            assert job is not None
            assert str(job.investigation_id) == second["id"]
            assert claim_next(session, utc_now()) is None


def test_an_abandoned_investigation_is_ended_and_a_late_result_is_dropped(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    began = utc_now()
    with session_factory() as session:
        job = claim_next(session, began)
        assert job is not None
        assert fail_interrupted(session, began + TIME_LIMIT) == 0
        assert fail_interrupted(session, began + TIME_LIMIT + timedelta(seconds=1)) == 1

        assert not complete(session, job.investigation_id, [])
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.INTERRUPTED)
    start(client, incident_id)  # nothing is left blocking another attempt


@pytest.mark.parametrize("statement", ["UPDATE evidence SET content = 'x'", "DELETE FROM evidence"])
def test_evidence_cannot_be_changed(
    client: TestClient, engine: Engine, session_factory: sessionmaker[Session], statement: str
) -> None:
    start(client, report(client))
    run(session_factory)
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as connection:
        connection.execute(text(statement))


def test_the_database_wants_a_reason_for_every_failure(
    client: TestClient, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    start(client, report(client))
    with (
        pytest.raises(IntegrityError, match="failure_has_a_reason"),
        engine.begin() as connection,
    ):
        connection.execute(text("UPDATE investigations SET status = 'failed'"))
    with session_factory() as session:
        assert session.scalars(select(Investigation)).one().end_reason is None
