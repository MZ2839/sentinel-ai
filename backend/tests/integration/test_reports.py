"""Reads the report of an incident at each step, from the first message to a measured recovery."""

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window, label
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.investigations.run import run_next
from sentinel.llm.scripted import ScriptedModel
from sentinel.remediation.catalogue import Action
from sentinel.remediation.checks import Result
from sentinel.remediation.run import repair_next
from sentinel.remediation.service import list_unmeasured, record_measurements

pytestmark = pytest.mark.integration

RECORDING = Recording.model_validate_json(
    (Path(__file__).parents[1] / "recordings" / "kp-q1.json").read_text()
)
URL = "/api/v1/incidents"


_ITEMS = collect_all(RecordedSource(RECORDING), Window.ending(RECORDING.ended_at))
UNUSUAL = [label(number) for number, item in enumerate(_ITEMS, start=1) if item.unusual]


class Operations:
    def carry_out(self, action: Action) -> bool:
        return action is Action.RESUME_WORKER


def report(client: TestClient, incident_id: UUID | str) -> str:
    response = client.get(f"{URL}/{incident_id}/report")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/markdown")
    return response.text


def test_the_report_follows_an_incident_to_its_end(
    client: TestClient, approver: TestClient, session_factory: sessionmaker[Session]
) -> None:
    body = {"title": "No emails", "description": "Bookings work.", "service": "notifier-worker"}
    incident_id = client.post(URL, json=body).json()["id"]
    assert "**Not investigated yet.**" in report(client, incident_id)

    client.post(f"{URL}/{incident_id}/investigations")
    cause = {
        "explanation": "The evidence shows it.",
        "cause": "worker_paused",
        "supports": UNUSUAL,
        "contradicts": [],
    }
    model = ScriptedModel(json.dumps({"causes": [cause]}))
    source = RecordedSource(RECORDING)
    assert run_next(session_factory, source, model, lambda: RECORDING.ended_at)
    text = report(client, incident_id)
    assert "**Most likely cause: `worker_paused`.**" in text
    assert "### Repair 1: Resume the notification worker" in text
    assert "Nobody has decided yet." in text
    assert "**Not finished.** The incident is awaiting approval." in text

    [request] = client.get(f"{URL}/{incident_id}/remediations").json()
    decision = {"decision": "approved", "request_hash": request["request_hash"], "note": "Agreed."}
    approver.post(f"/api/v1/remediations/{request['id']}/decision", json=decision)
    assert repair_next(session_factory, Operations())
    assert "**It has not been measured" in report(client, incident_id)

    with session_factory() as session:
        [repaired] = list_unmeasured(session)
        good = [
            Result("queue_drains", [90, 40, 9, 3], True),
            Result("emails_are_sent", [9.0] * 4, True),
        ]
        assert record_measurements(session, repaired, good)
    text = report(client, incident_id)
    assert "**Resolved.** A repair was carried out, and measurements showed" in text
    assert "Approver **approved** it" in text
    assert "Agreed." in text
    assert "| The queue is short or shrinking | 90, 40, 9, 3 | Yes |" in text
    assert "@example.com" not in text  # names only, as everywhere else

    events = client.get(f"{URL}/{incident_id}/events").json()
    assert text.partition("## Timeline")[2].count("\n| 2") == len(events)


def test_a_report_needs_an_incident_and_a_signed_in_person(
    client: TestClient, anonymous: TestClient, incident_id: UUID
) -> None:
    assert client.get(f"{URL}/{uuid4()}/report").status_code == 404
    assert anonymous.get(f"{URL}/{incident_id}/report").status_code == 401


def test_reading_a_report_changes_nothing(client: TestClient, incident_id: UUID) -> None:
    before = client.get(f"{URL}/{incident_id}").json()
    report(client, incident_id)
    assert client.get(f"{URL}/{incident_id}").json() == before
