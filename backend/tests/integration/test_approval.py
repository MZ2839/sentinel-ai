"""Who may approve a repair, what exactly they approve, and everything that must be refused."""

from collections.abc import Callable
from datetime import timedelta
from threading import Barrier, Thread
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.auth.models import User
from sentinel.auth.permissions import Role
from sentinel.core.audit import AuditEntry
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError
from sentinel.incidents.models import Incident
from sentinel.incidents.schemas import IncidentCreate
from sentinel.incidents.service import create_incident
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.investigations.models import Investigation, InvestigationStatus
from sentinel.remediation.catalogue import Action
from sentinel.remediation.models import Decision, RemediationExecution
from sentinel.remediation.service import APPROVAL_TIME, close_unanswered, decide, suggest

pytestmark = pytest.mark.integration

URL = "/api/v1/remediations"


@pytest.fixture
def approver(sign_in: Callable[[Role], TestClient]) -> TestClient:
    return sign_in(Role.APPROVER)


@pytest.fixture
def incident_id(session_factory: sessionmaker[Session]) -> UUID:
    """An incident with a repair that waits for a person."""
    with session_factory() as session:
        data = IncidentCreate(title="No emails", description="Bookings work.")
        incident_id = create_incident(session, data, SYSTEM).id
    suggest_repair(session_factory, incident_id)
    return incident_id


def suggest_repair(sessions: sessionmaker[Session], incident_id: UUID) -> None:
    """As if an investigation had just found that the worker is paused."""
    with sessions() as session:
        incident = session.get_one(Incident, incident_id)
        incident.status = IncidentStatus.INVESTIGATING
        found = Investigation(id=uuid4(), incident_id=incident_id)
        found.status = InvestigationStatus.COMPLETED
        session.add(found)
        session.flush()
        suggest(session, incident, found.id, Action.RESUME_WORKER, utc_now())
        session.commit()


def requests(client: TestClient, incident_id: UUID) -> list[dict[str, Any]]:
    return client.get(f"/api/v1/incidents/{incident_id}/remediations").json()


def incident_status(client: TestClient, incident_id: UUID) -> str:
    return client.get(f"/api/v1/incidents/{incident_id}").json()["status"]


def answer(client: TestClient, request: dict[str, Any], **changes: str) -> tuple[int, Any]:
    body = {"decision": "approved", "request_hash": request["request_hash"]} | changes
    response = client.post(f"{URL}/{request['id']}/decision", json=body)
    return response.status_code, response.json()


def test_an_approval_is_recorded_and_queues_the_repair(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    [request] = requests(approver, incident_id)
    assert "Nothing is deleted" in request["effect"]
    status, result = answer(approver, request, note="Evidence E5 and E17 agree.")

    assert (status, result["status"]) == (200, "approved")
    approval = result["approval"]
    assert (approval["decision"], approval["decider"]["name"]) == ("approved", "Approver")
    assert approval["request_hash"] == request["request_hash"]
    # Approved and waiting. The API cannot carry it out.
    assert result["execution"]["status"] == "queued"
    assert incident_status(approver, incident_id) == "remediating"

    events = approver.get(f"/api/v1/incidents/{incident_id}/events").json()
    assert [(e["event_type"], e["actor"]) for e in events[-2:]] == [
        ("repair_approved", "operator"),
        ("status_changed", "system"),
    ]
    with session_factory() as session:
        entry = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc())).first()
        assert entry is not None
        assert (entry.action, entry.object_id) == ("repair_approved", request["id"])
        assert entry.actor_id is not None
        assert entry.payload["request_hash"] == request["request_hash"]


def test_a_rejection_ends_it_and_nothing_is_queued(approver: TestClient, incident_id: UUID) -> None:
    [request] = requests(approver, incident_id)
    status, result = answer(approver, request, decision="rejected", note="Paused on purpose.")
    assert (status, result["status"], result["execution"]) == (200, "rejected", None)
    assert incident_status(approver, incident_id) == "investigating"
    last = approver.get(f"/api/v1/incidents/{incident_id}/events").json()[-1]
    assert last["payload"]["note"] == "Paused on purpose."


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_other_roles_can_read_it_but_not_decide(
    sign_in: Callable[[Role], TestClient], incident_id: UUID, role: Role
) -> None:
    client = sign_in(role)
    [request] = requests(client, incident_id)
    status, result = answer(client, request)
    assert (status, result["error"]["code"]) == (403, "permission_denied")
    assert client.get(f"{URL}/{request['id']}").json()["status"] == "pending"
    assert incident_status(client, incident_id) == "awaiting_approval"


def test_nobody_can_move_the_incident_past_approval_by_hand(
    approver: TestClient, incident_id: UUID
) -> None:
    version = approver.get(f"/api/v1/incidents/{incident_id}").json()["version"]
    for target in ("remediating", "verifying", "resolved"):
        body = {"status": target, "version": version}
        response = approver.post(f"/api/v1/incidents/{incident_id}/transitions", json=body)
        assert response.status_code == 409, target


def test_the_second_decision_is_refused(approver: TestClient, incident_id: UUID) -> None:
    [request] = requests(approver, incident_id)
    assert answer(approver, request, decision="rejected")[0] == 200
    status, result = answer(approver, request)
    assert (status, result["error"]["message"]) == (409, "This request is already rejected.")


@pytest.mark.parametrize(
    "change",
    [
        "target = 'parcels-api'",
        "action = 'delete_everything'",
        """parameters = '{"count": 1}'""",
        "expires_at = expires_at + interval '1 day'",
    ],
)
def test_approval_covers_only_what_the_person_read(
    approver: TestClient, incident_id: UUID, engine: Engine, change: str
) -> None:
    [read] = requests(approver, incident_id)
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE remediation_requests SET {change}"))  # noqa: S608
    status, result = answer(approver, read)
    assert status == 409
    assert "not the request that you read" in result["error"]["message"]
    assert requests(approver, incident_id)[0]["request_hash"] != read["request_hash"]


def test_a_hash_for_one_request_does_not_approve_another(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    [first] = requests(approver, incident_id)
    answer(approver, first, decision="rejected")
    suggest_repair(session_factory, incident_id)
    second = requests(approver, incident_id)[0]
    assert second["id"] != first["id"]
    assert answer(approver, second, request_hash=first["request_hash"])[0] == 409


def test_a_request_expires(
    approver: TestClient, incident_id: UUID, engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("UPDATE remediation_requests SET expires_at = now()"))
    [request] = requests(approver, incident_id)
    status, result = answer(approver, request)
    assert (status, "has expired" in result["error"]["message"]) == (409, True)

    # The worker then moves the incident on, so that a person can start again.
    with session_factory() as session:
        assert close_unanswered(session, utc_now()) == 1
        assert close_unanswered(session, utc_now()) == 0
    assert requests(approver, incident_id)[0]["status"] == "expired"
    assert incident_status(approver, incident_id) == "investigating"


def test_a_request_is_left_alone_until_it_expires(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as session:
        assert close_unanswered(session, utc_now() + APPROVAL_TIME - timedelta(minutes=1)) == 0
    assert requests(approver, incident_id)[0]["status"] == "pending"


def test_an_old_request_cannot_be_approved_after_the_incident_moved_on(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    version = approver.get(f"/api/v1/incidents/{incident_id}").json()["version"]
    body = {"status": "escalated", "version": version}
    approver.post(f"/api/v1/incidents/{incident_id}/transitions", json=body)
    [old] = requests(approver, incident_id)
    status, result = answer(approver, old)
    assert (status, "no longer waiting" in result["error"]["message"]) == (409, True)

    # A new investigation makes the incident wait again. The old request must stay dead.
    suggest_repair(session_factory, incident_id)
    new, old = requests(approver, incident_id)
    assert (new["status"], old["status"]) == ("pending", "withdrawn")
    assert answer(approver, old)[0] == 409
    assert answer(approver, new)[0] == 200


def test_the_worker_withdraws_a_request_when_the_incident_moved_on(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    version = approver.get(f"/api/v1/incidents/{incident_id}").json()["version"]
    body = {"status": "escalated", "version": version}
    approver.post(f"/api/v1/incidents/{incident_id}/transitions", json=body)
    with session_factory() as session:
        assert close_unanswered(session, utc_now()) == 1
    assert requests(approver, incident_id)[0]["status"] == "withdrawn"
    assert incident_status(approver, incident_id) == "escalated"


def test_people_who_decide_at_the_same_moment_make_one_decision(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    [request] = requests(approver, incident_id)
    with session_factory() as session:
        person = Caller.person(session.scalars(select(User.id)).one())
    together = Barrier(2)
    results: list[str] = []

    def press(decision: Decision) -> None:
        with session_factory() as session:
            together.wait(timeout=5)
            try:
                decide(session, UUID(request["id"]), decision, request["request_hash"], person)
                results.append("saved")
            except ConflictError:
                results.append("refused")

    threads = [Thread(target=press, args=[decision]) for decision in Decision]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(results) == ["refused", "saved"]
    with session_factory() as session:
        assert len(session.scalars(select(RemediationExecution)).all()) <= 1


def test_the_system_cannot_approve(
    approver: TestClient, incident_id: UUID, session_factory: sessionmaker[Session]
) -> None:
    [request] = requests(approver, incident_id)
    with session_factory() as session, pytest.raises(ValueError, match="Only a person"):
        decide(session, UUID(request["id"]), Decision.APPROVED, request["request_hash"], SYSTEM)


@pytest.mark.parametrize(
    "statement", ["UPDATE approvals SET request_hash = 'x'", "DELETE FROM approvals"]
)
def test_a_decision_cannot_be_changed(
    approver: TestClient, incident_id: UUID, engine: Engine, statement: str
) -> None:
    answer(approver, requests(approver, incident_id)[0])
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as connection:
        connection.execute(text(statement))


def test_the_database_refuses_to_carry_out_one_request_twice(
    approver: TestClient, incident_id: UUID, engine: Engine
) -> None:
    answer(approver, requests(approver, incident_id)[0])
    statement = text(
        "INSERT INTO remediation_executions (id, request_id, status, created_at)"
        " SELECT gen_random_uuid(), request_id, 'queued', now() FROM remediation_executions"
    )
    with pytest.raises(IntegrityError, match="uq_"), engine.begin() as connection:
        connection.execute(statement)
