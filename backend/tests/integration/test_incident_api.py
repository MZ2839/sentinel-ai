from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from sentinel.auth.permissions import Role

pytestmark = pytest.mark.integration

URL = "/api/v1/incidents"


def create(client: TestClient, **fields: Any) -> dict[str, Any]:
    body = {"title": "Delayed notifications", "description": "No emails since 9 am.", **fields}
    response = client.post(URL, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def move(client: TestClient, incident: dict[str, Any], status: str, **fields: Any) -> Any:
    body = {"status": status, "version": incident["version"], **fields}
    return client.post(f"{URL}/{incident['id']}/transitions", json=body)


def test_ready(client: TestClient) -> None:
    assert client.get("/health/ready").json() == {"status": "ok", "database": "ok"}


def test_create_and_read(client: TestClient) -> None:
    created = create(client, severity="p2", service="notifier-worker")
    assert created["status"] == "open"
    assert created["reference"].startswith("INC-")
    assert created["service"] == {"slug": "notifier-worker", "name": "Notification worker"}
    assert client.get(f"{URL}/{created['id']}").json() == created


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "  "},
        {"severity": "p9"},
        {"description": ""},
        {"severty": "p1"},
        # PostgreSQL cannot store these two, which would be an error of ours and not of the sender.
        {"title": "Broken \x00 title"},
        {"description": "Broken \x00 text"},
        {"service": "\x00"},
    ],
)
def test_invalid_input_is_rejected(client: TestClient, fields: dict[str, str]) -> None:
    body = {"title": "Valid title", "description": "Valid", **fields}
    assert client.post(URL, json=body).status_code == 422


@pytest.mark.parametrize("query", ["search=%00", "service=%00", f"offset={10**20}"])
def test_a_list_cannot_be_asked_for_the_impossible(client: TestClient, query: str) -> None:
    assert client.get(f"{URL}?{query}").status_code == 422


def test_unknown_service_and_incident(client: TestClient) -> None:
    body = {"title": "Valid title", "description": "Valid", "service": "nope"}
    assert client.post(URL, json=body).status_code == 404
    response = client.get(f"{URL}/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_transitions_are_recorded(client: TestClient) -> None:
    incident = create(client)
    incident = move(client, incident, "investigating").json()
    incident = move(client, incident, "resolved", note="Cleared by itself").json()
    assert incident["resolved_at"] is not None
    assert incident["allowed_transitions"] == ["closed", "investigating"]

    events = client.get(f"{URL}/{incident['id']}/events").json()
    assert [event["event_type"] for event in events] == [
        "created",
        "status_changed",
        "status_changed",
    ]
    assert events[-1]["payload"] == {
        "from": "investigating",
        "to": "resolved",
        "note": "Cleared by itself",
    }


def test_changes_name_the_person_who_made_them(
    client: TestClient, sign_in: Callable[[Role], TestClient]
) -> None:
    incident = create(client)
    assert incident["reporter"]["name"] == "Operator"

    approver = sign_in(Role.APPROVER)
    assert move(approver, incident, "investigating").json()["reporter"]["name"] == "Operator"
    events = client.get(f"{URL}/{incident['id']}/events").json()
    assert [event["user"]["name"] for event in events] == ["Operator", "Approver"]
    assert "@" not in str(events)  # email addresses stay private


def test_reopening_clears_the_resolution_time(client: TestClient) -> None:
    incident = move(client, create(client), "investigating").json()
    incident = move(client, incident, "resolved").json()
    incident = move(client, incident, "investigating").json()
    assert incident["resolved_at"] is None


def test_forbidden_transition_changes_nothing(client: TestClient) -> None:
    incident = create(client)
    response = move(client, incident, "remediating")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"
    assert client.get(f"{URL}/{incident['id']}").json() == incident
    assert len(client.get(f"{URL}/{incident['id']}/events").json()) == 1


def test_stale_version_is_rejected(client: TestClient) -> None:
    original = create(client)
    assert move(client, original, "investigating").status_code == 200
    response = move(client, original, "escalated")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "version_conflict"


def test_update_changes_only_what_is_sent(client: TestClient) -> None:
    incident = create(client, category="errors", service="parcels-api")
    response = client.patch(
        f"{URL}/{incident['id']}",
        json={"version": incident["version"], "severity": "p1", "service": None},
    )
    updated = response.json()
    assert (updated["severity"], updated["service"]) == ("p1", None)
    assert updated["category"] == "errors"
    event = client.get(f"{URL}/{incident['id']}/events").json()[-1]
    assert event["payload"]["changes"] == {
        "severity": {"from": "p3", "to": "p1"},
        "service": {"from": "parcels-api", "to": None},
    }


def test_update_without_a_change_adds_no_event(client: TestClient) -> None:
    incident = create(client)
    body = {"version": incident["version"], "severity": incident["severity"]}
    assert client.patch(f"{URL}/{incident['id']}", json=body).json() == incident
    assert len(client.get(f"{URL}/{incident['id']}/events").json()) == 1


def test_severity_cannot_be_cleared(client: TestClient) -> None:
    incident = create(client)
    body = {"version": incident["version"], "severity": None}
    assert client.patch(f"{URL}/{incident['id']}", json=body).status_code == 422


def test_filter_search_sort_and_page(client: TestClient) -> None:
    create(client, title="Slow API", severity="p3", service="parcels-api")
    create(client, title="Disk at 100%", severity="p1")
    create(client, title="Queue backlog", severity="p2")

    def titles(**params: Any) -> list[str]:
        response = client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [item["title"] for item in response.json()["items"]]

    assert titles() == ["Queue backlog", "Disk at 100%", "Slow API"]
    assert titles(sort="severity") == ["Disk at 100%", "Queue backlog", "Slow API"]
    assert titles(severity=["p1", "p2"], sort="oldest") == ["Disk at 100%", "Queue backlog"]
    assert titles(service="parcels-api") == ["Slow API"]
    assert titles(status="closed") == []
    assert titles(search="0%") == ["Disk at 100%"]  # % must not act as a wildcard
    assert titles(search="slow") == ["Slow API"]

    page = client.get(URL, params={"limit": 1, "offset": 1}).json()
    assert (page["total"], [item["title"] for item in page["items"]]) == (3, ["Disk at 100%"])
    assert client.get(URL, params={"limit": 101}).status_code == 422
