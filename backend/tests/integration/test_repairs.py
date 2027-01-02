"""Carries out approved repairs with a stand-in for the operations service, and measures them."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.audit import AuditEntry
from sentinel.core.db import utc_now
from sentinel.core.errors import EvidenceSourceError, RepairNotDoneError, RepairUnknownError
from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.sources import EventCount, LogLine, Period, Point
from sentinel.remediation.catalogue import Action
from sentinel.remediation.checks import STEP, TIME_LIMIT, first_check
from sentinel.remediation.models import RemediationExecution, RemediationRequest
from sentinel.remediation.run import measure_repairs, repair_next
from sentinel.remediation.service import (
    CARRYING_OUT_TIME,
    claim_next,
    give_up_on_interrupted,
    record_done,
)

FIRST_CHECK = first_check(Action.RESUME_WORKER)

pytestmark = pytest.mark.integration

Meanwhile = Callable[[], None]


class FakeOperations:
    """Counts what it was asked for. Everything that must not happen is checked with `asked`."""

    def __init__(self, result: bool | Exception = True, meanwhile: Meanwhile | None = None) -> None:
        self.asked: list[Action] = []
        self._result = result
        self._meanwhile = meanwhile

    def carry_out(self, action: Action) -> bool:
        self.asked.append(action)
        if self._meanwhile:
            self._meanwhile()
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class FakeMetrics:
    """The queue changes by the same amount every 15 seconds. Emails are sent at a fixed rate."""

    def __init__(self, queue_change: float = -50, emails: float = 9) -> None:
        self.queue_change = queue_change
        self.emails = emails
        self.away = False
        self.meanwhile: Meanwhile | None = None

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        if self.meanwhile:
            self.meanwhile()
        if self.away:
            raise EvidenceSourceError("prometheus did not give a usable reply.")
        count = int((period.end - period.start) / STEP) + 1
        queue = [max(0.0, 200 + self.queue_change * n) for n in range(count)]
        values = {Metric.QUEUE_LENGTH: queue, Metric.EMAIL_RATE: [self.emails] * count}[metric]
        return [Point(period.start + STEP * n, value) for n, value in enumerate(values)]

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        raise AssertionError

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        raise AssertionError


@pytest.fixture
def approved(approver: TestClient, incident_id: UUID) -> UUID:
    """An incident with a repair that a person has just approved."""
    request = read(approver, incident_id)
    body = {"decision": "approved", "request_hash": request["request_hash"]}
    response = approver.post(f"/api/v1/remediations/{request['id']}/decision", json=body)
    assert response.status_code == 200, response.text
    return incident_id


def read(client: TestClient, incident_id: UUID) -> dict[str, Any]:
    """The newest request, with everything that happened to it."""
    return client.get(f"/api/v1/incidents/{incident_id}/remediations").json()[0]


def status(client: TestClient, incident_id: UUID) -> str:
    return client.get(f"/api/v1/incidents/{incident_id}").json()["status"]


def last_note(client: TestClient, incident_id: UUID) -> str:
    return client.get(f"/api/v1/incidents/{incident_id}/events").json()[-1]["payload"]["note"]


def finished_at(client: TestClient, incident_id: UUID) -> datetime:
    return datetime.fromisoformat(read(client, incident_id)["execution"]["finished_at"])


def test_an_approved_repair_is_carried_out_once_and_resolved_by_measurements(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    operations = FakeOperations()
    assert repair_next(session_factory, operations)
    assert not repair_next(session_factory, operations)
    assert operations.asked == [Action.RESUME_WORKER]

    # It was carried out, and that alone resolves nothing.
    done = read(approver, approved)["execution"]
    assert (done["status"], done["changed"], done["verifications"]) == ("done", True, [])
    assert status(approver, approved) == "verifying"

    at = finished_at(approver, approved)
    early = at + FIRST_CHECK - timedelta(seconds=1)
    assert not measure_repairs(session_factory, FakeMetrics(), lambda: early)
    assert status(approver, approved) == "verifying"

    assert measure_repairs(session_factory, FakeMetrics(), lambda: at + FIRST_CHECK)
    assert status(approver, approved) == "resolved"
    assert read(approver, approved)["execution"]["verifications"] == [
        {
            "check_key": "emails_are_sent",
            "observed": [9, 9, 9, 9],
            "passed": True,
            "title": "Emails are being sent",
        },
        {
            "check_key": "queue_drains",
            "observed": [200, 150, 100, 50],
            "passed": True,
            "title": "The queue is short or shrinking",
        },
    ]
    assert not measure_repairs(session_factory, FakeMetrics(), lambda: at + FIRST_CHECK)

    events = approver.get(f"/api/v1/incidents/{approved}/events").json()
    assert [(e["event_type"], e["payload"].get("to")) for e in events[-8:]] == [
        ("repair_suggested", None),
        ("status_changed", "awaiting_approval"),
        ("repair_approved", None),
        ("status_changed", "remediating"),
        ("repair_finished", None),
        ("status_changed", "verifying"),
        ("repair_measured", None),
        ("status_changed", "resolved"),
    ]


@pytest.mark.parametrize(
    "metrics",
    [
        FakeMetrics(queue_change=30, emails=0),
        FakeMetrics(queue_change=0),
        FakeMetrics(queue_change=-50, emails=0),
    ],
)
def test_a_repair_that_does_not_help_is_never_resolved(
    approver: TestClient,
    approved: UUID,
    session_factory: sessionmaker[Session],
    metrics: FakeMetrics,
) -> None:
    repair_next(session_factory, FakeOperations())
    at = finished_at(approver, approved)
    now = at + FIRST_CHECK
    while now < at + TIME_LIMIT:
        assert not measure_repairs(session_factory, metrics, lambda now=now: now)
        assert status(approver, approved) == "verifying"
        now += STEP
    assert measure_repairs(session_factory, metrics, lambda: at + TIME_LIMIT)
    assert status(approver, approved) == "escalated"
    assert "do not show it worked" in last_note(approver, approved)
    results = read(approver, approved)["execution"]["verifications"]
    assert not all(result["passed"] for result in results)


def test_when_nothing_changed_the_repair_gets_no_credit(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    repair_next(session_factory, FakeOperations(result=False))
    execution = read(approver, approved)["execution"]
    assert (execution["status"], execution["changed"]) == ("done", False)
    assert status(approver, approved) == "escalated"
    assert "nothing to change" in last_note(approver, approved)

    # Things may improve by themselves. That must not look like a repair that worked.
    later = finished_at(approver, approved) + FIRST_CHECK
    assert not measure_repairs(session_factory, FakeMetrics(), lambda: later)
    assert status(approver, approved) == "escalated"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("remediation_requests SET target = 'parcels-api'", "not the repair that was approved"),
        ("remediation_requests SET action = 'delete_all'", "not the repair that was approved"),
        (
            """remediation_requests SET parameters = '{"count": 1}'""",
            "not the repair that was approved",
        ),
        (
            "remediation_requests SET expires_at = expires_at + interval '1 day'",
            "not the repair that was approved",
        ),
        ("users SET role = 'operator'", "may no longer approve"),
        ("incidents SET status = 'escalated'", "has moved on"),
    ],
)
def test_the_approval_is_checked_again_before_anything_is_done(
    approver: TestClient,
    approved: UUID,
    engine: Engine,
    session_factory: sessionmaker[Session],
    change: str,
    reason: str,
) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE {change}"))
    operations = FakeOperations()
    repair_next(session_factory, operations)
    assert operations.asked == []

    execution = read(approver, approved)["execution"]
    assert execution["status"] == "refused"
    assert reason in execution["detail"]
    assert status(approver, approved) == "escalated"
    with session_factory() as session:
        entry = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc())).first()
        assert entry is not None
        assert (entry.action, entry.payload["reason"]) == ("repair_refused", execution["detail"])


@pytest.mark.parametrize("change", ["action = 'delete_all'", "target = 'parcels-api'"])
def test_a_person_cannot_approve_something_that_is_not_in_the_catalogue(
    approver: TestClient,
    incident_id: UUID,
    engine: Engine,
    session_factory: sessionmaker[Session],
    change: str,
) -> None:
    """The approval is genuine here, so only the catalogue can stop it."""
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE remediation_requests SET {change}"))  # noqa: S608
    request = read(approver, incident_id)
    body = {"decision": "approved", "request_hash": request["request_hash"]}
    url = f"/api/v1/remediations/{request['id']}/decision"
    assert approver.post(url, json=body).status_code == 200

    operations = FakeOperations()
    repair_next(session_factory, operations)
    assert operations.asked == []
    assert "no longer permitted" in read(approver, incident_id)["execution"]["detail"]
    assert status(approver, incident_id) == "escalated"


def test_an_approval_that_expired_while_waiting_is_refused(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    expiry = datetime.fromisoformat(read(approver, approved)["expires_at"])
    operations = FakeOperations()
    repair_next(session_factory, operations, lambda: expiry)
    assert operations.asked == []
    assert "expired" in read(approver, approved)["execution"]["detail"]


@pytest.mark.parametrize("decision", [None, "rejected"])
def test_a_queued_repair_without_an_approval_is_refused(
    approver: TestClient,
    incident_id: UUID,
    session_factory: sessionmaker[Session],
    engine: Engine,
    decision: str | None,
) -> None:
    """As if a mistake elsewhere had queued it. The worker must not trust the queue."""
    request = read(approver, incident_id)
    if decision:
        body = {"decision": decision, "request_hash": request["request_hash"]}
        approver.post(f"/api/v1/remediations/{request['id']}/decision", json=body)
    with session_factory() as session:
        session.add(RemediationExecution(id=uuid4(), request_id=UUID(request["id"])))
        session.commit()
    with engine.begin() as connection:
        connection.execute(text("UPDATE incidents SET status = 'remediating'"))

    operations = FakeOperations()
    repair_next(session_factory, operations)
    assert operations.asked == []
    execution = read(approver, incident_id)["execution"]
    assert (execution["status"], execution["detail"]) == ("refused", "Nobody approved this repair.")


@pytest.mark.parametrize(
    ("error", "result", "detail"),
    [
        (RepairNotDoneError("It could not be reached."), "failed", "Nothing was changed."),
        (RepairUnknownError("It did not answer."), "unknown", "may or may not have been"),
        (RuntimeError("password=hunter2"), "unknown", "may or may not have been"),
    ],
)
def test_a_repair_that_goes_wrong_goes_to_a_person_and_is_not_repeated(
    approver: TestClient,
    approved: UUID,
    session_factory: sessionmaker[Session],
    error: Exception,
    result: str,
    detail: str,
) -> None:
    operations = FakeOperations(error)
    assert repair_next(session_factory, operations)
    assert not repair_next(session_factory, operations)
    assert len(operations.asked) == 1

    execution = read(approver, approved)["execution"]
    assert (execution["status"], execution["changed"]) == (result, None)
    assert detail in execution["detail"]
    assert "hunter2" not in execution["detail"]
    assert status(approver, approved) == "escalated"


def test_a_worker_that_stops_during_a_repair_leaves_an_unknown_result(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    began = utc_now()
    with session_factory() as session:
        repair = claim_next(session, began)
        assert repair is not None
    assert read(approver, approved)["execution"]["status"] == "started"  # saved before asking

    operations = FakeOperations()
    assert not repair_next(session_factory, operations)
    with session_factory() as session:
        assert give_up_on_interrupted(session, began + CARRYING_OUT_TIME) == 0
        late = began + CARRYING_OUT_TIME + timedelta(seconds=1)
        assert give_up_on_interrupted(session, late) == 1
        assert not record_done(session, repair, changed=True)
    assert not repair_next(session_factory, operations)
    assert operations.asked == []
    assert read(approver, approved)["execution"]["status"] == "unknown"
    assert status(approver, approved) == "escalated"


def test_measuring_waits_while_prometheus_is_away_and_then_goes_on(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    repair_next(session_factory, FakeOperations())
    at = finished_at(approver, approved)
    metrics = FakeMetrics()
    metrics.away = True
    assert not measure_repairs(session_factory, metrics, lambda: at + FIRST_CHECK)
    metrics.away = False
    assert measure_repairs(session_factory, metrics, lambda: at + FIRST_CHECK + STEP)
    assert status(approver, approved) == "resolved"


def test_a_repair_that_could_not_be_measured_is_not_resolved(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    repair_next(session_factory, FakeOperations())
    metrics = FakeMetrics()
    metrics.away = True
    late = finished_at(approver, approved) + TIME_LIMIT
    assert measure_repairs(session_factory, metrics, lambda: late)
    assert status(approver, approved) == "escalated"
    results = read(approver, approved)["execution"]["verifications"]
    assert [(r["observed"], r["passed"]) for r in results] == [([], False), ([], False)]


def test_no_database_connection_is_held_while_repairing_or_measuring(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    engine = session_factory.kw["bind"]
    in_use: list[int] = []

    def look() -> None:
        in_use.append(engine.pool.checkedout())

    repair_next(session_factory, FakeOperations(meanwhile=look))
    metrics = FakeMetrics()
    metrics.meanwhile = look
    late = finished_at(approver, approved) + FIRST_CHECK
    measure_repairs(session_factory, metrics, lambda: late)
    assert in_use == [0, 0, 0]


def test_two_workers_never_carry_out_the_same_repair(
    approved: UUID, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    operations = FakeOperations()
    with engine.connect() as other_worker:
        other_worker.execute(text("SELECT id FROM remediation_executions FOR UPDATE"))
        assert not repair_next(session_factory, operations)
    assert operations.asked == []


def test_a_result_that_arrives_while_the_worker_is_given_up_on_is_dropped(
    approver: TestClient, approved: UUID, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    """The slow worker has read "started" already, and has to look again once it may continue."""
    with session_factory() as session:
        repair = claim_next(session, utc_now())
        assert repair is not None

    def record() -> bool:
        with session_factory() as session:
            return record_done(session, repair, changed=True)

    with ThreadPoolExecutor(1) as pool, engine.connect() as other_worker:
        other_worker.execute(text("SELECT id FROM incidents FOR UPDATE"))
        late = pool.submit(record)
        wait_until_blocked(engine)
        other_worker.execute(
            text("UPDATE remediation_executions SET status = 'unknown', finished_at = now()")
        )
        other_worker.commit()
        assert not late.result(timeout=10)
    assert read(approver, approved)["execution"]["status"] == "unknown"


def wait_until_blocked(engine: Engine) -> None:
    waiting = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    for _ in range(200):
        with engine.connect() as connection:
            if connection.scalar(waiting):
                return
        time.sleep(0.02)
    raise AssertionError("Nothing is waiting for the lock.")


def test_people_cannot_interfere_while_a_repair_is_running(
    approver: TestClient, approved: UUID, session_factory: sessionmaker[Session]
) -> None:
    url = f"/api/v1/incidents/{approved}"
    for expected in ("remediating", "verifying"):
        incident = approver.get(url).json()
        assert (incident["status"], incident["allowed_transitions"]) == (expected, [])
        assert approver.post(f"{url}/investigations").status_code == 409
        repair_next(session_factory, FakeOperations())


@pytest.mark.parametrize(
    "statement", ["UPDATE verifications SET passed = true", "DELETE FROM verifications"]
)
def test_measurements_cannot_be_changed(
    approver: TestClient,
    approved: UUID,
    engine: Engine,
    session_factory: sessionmaker[Session],
    statement: str,
) -> None:
    repair_next(session_factory, FakeOperations())
    late = finished_at(approver, approved) + TIME_LIMIT
    measure_repairs(session_factory, FakeMetrics(queue_change=30), lambda: late)
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as connection:
        connection.execute(text(statement))


def test_the_database_wants_to_know_whether_a_finished_repair_changed_anything(
    approved: UUID, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    with (
        pytest.raises(IntegrityError, match="done_says_what_changed"),
        engine.begin() as connection,
    ):
        connection.execute(text("UPDATE remediation_executions SET status = 'done'"))
    with session_factory() as session:
        assert session.scalars(select(RemediationRequest)).one().execution is not None
