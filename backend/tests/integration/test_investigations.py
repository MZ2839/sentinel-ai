"""Runs investigations with recordings and prepared answers, so only the database is needed."""

import json
from collections.abc import Callable, Mapping
from datetime import timedelta
from decimal import Decimal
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
from sentinel.core.errors import (
    ConflictError,
    EvidenceSourceError,
    ModelUnavailableError,
    VersionConflictError,
)
from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import EvidenceItem, EvidenceKind, Window, label
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.evidence.sources import EventCount, EvidenceSource, Period, Point
from sentinel.incidents.models import Incident
from sentinel.incidents.service import transition_incident
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.investigations import run as run_module
from sentinel.investigations.diagnosis import Answer, Outcome
from sentinel.investigations.limits import DEFAULT_LIMITS, Limits
from sentinel.investigations.models import EndReason, Investigation
from sentinel.investigations.run import run_next
from sentinel.investigations.service import (
    TIME_LIMIT,
    claim_next,
    complete,
    fail_interrupted,
    save_evidence,
    start_investigation,
)
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.service import load_runbooks
from sentinel.llm.provider import ModelProvider, ModelReply
from sentinel.llm.scripted import ScriptedModel

pytestmark = pytest.mark.integration

ROOT = Path(__file__).parents[3]
RECORDING = Recording.model_validate_json(
    (ROOT / "backend" / "tests" / "recordings" / "kp-q1.json").read_text()
)
URL = "/api/v1/incidents"


def find_label(words: str) -> str:
    """The name that the recorded evidence with these words will be given."""
    items = collect_all(RecordedSource(RECORDING), Window.ending(RECORDING.ended_at))
    [number] = [n for n, item in enumerate(items, start=1) if words in item.content]
    return label(number)


QUEUE = find_label("Notifications waiting in the queue")
PAUSED = find_label('"consumption_paused"')


def answer(
    cause: str = "worker_paused",
    supports: tuple[str, ...] = (QUEUE, PAUSED),
    explanation: str = "It was paused.",
) -> str:
    proposal = {
        "explanation": explanation,
        "cause": cause,
        "supports": supports,
        "contradicts": ["E1"],
    }
    return json.dumps({"causes": [proposal]})


def report(client: TestClient) -> str:
    body = {"title": "Booking emails are not arriving", "description": "Bookings work."}
    return client.post(URL, json=body).json()["id"]


def start(client: TestClient, incident_id: str) -> dict[str, Any]:
    response = client.post(f"{URL}/{incident_id}/investigations")
    assert response.status_code == 202, response.text
    return response.json()


def read(client: TestClient, investigation: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"/api/v1/investigations/{investigation['id']}").json()


def run(
    sessions: sessionmaker[Session],
    source: RecordedSource | None = None,
    model: ModelProvider | None = None,
    limits: Limits = DEFAULT_LIMITS,
) -> bool:
    return run_next(
        sessions,
        source or RecordedSource(RECORDING),
        model or ScriptedModel(answer()),
        lambda: RECORDING.ended_at,
        limits,
    )


def test_an_investigation_from_start_to_diagnosis(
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

    assert result["outcome"] == "supported"
    assert result["hypotheses"] == [
        {
            "cause": "worker_paused",
            "explanation": "It was paused.",
            "supports": [QUEUE, PAUSED],
            "contradicts": ["E1"],
            "meaning": "The notification worker was told to leave the queue alone.",
        }
    ]
    [call] = result["model_calls"]
    assert (call["model"], call["input_tokens"], call["refused"]) == ("scripted", 100, None)
    # The repair comes from the catalogue. It waits for a person, and nothing has been done.
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "awaiting_approval"
    [request] = client.get(f"{URL}/{incident_id}/remediations").json()
    assert request["investigation_id"] == queued["id"]
    assert (request["action"], request["target"]) == ("resume_worker", "notifier-worker")
    assert (request["status"], request["approval"], request["execution"]) == ("pending", None, None)

    events = client.get(f"{URL}/{incident_id}/events").json()
    assert [(event["event_type"], event["actor"]) for event in events] == [
        ("created", "operator"),
        ("status_changed", "operator"),
        ("investigation_started", "operator"),
        ("investigation_finished", "system"),
        ("repair_suggested", "system"),
        ("status_changed", "system"),
    ]
    assert events[3]["payload"]["investigation_id"] == queued["id"]


def test_only_one_can_be_active_for_each_incident(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    first = start(client, incident_id)
    second = client.post(f"{URL}/{incident_id}/investigations")
    assert second.status_code == 409
    assert "is already being investigated" in second.json()["error"]["message"]
    start(client, report(client))  # another incident is not affected

    run(session_factory, model=ScriptedModel(answer(supports=(PAUSED,))))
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


@pytest.mark.parametrize(
    ("given", "outcome", "note"),
    [
        (answer("unknown", ()), "unknown", "could not be found"),
        (answer(supports=(PAUSED,)), "unsupported", "both a metric and a log"),
        (answer("traffic_surge"), "supported", "no permitted repair"),
    ],
)
def test_a_diagnosis_without_a_repair_is_kept_and_goes_to_a_person(
    client: TestClient,
    session_factory: sessionmaker[Session],
    given: str,
    outcome: str,
    note: str,
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    run(session_factory, model=ScriptedModel(given))
    result = read(client, investigation)
    assert (result["status"], result["outcome"]) == ("completed", outcome)
    assert len(result["hypotheses"]) == 1
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "escalated"
    last = client.get(f"{URL}/{incident_id}/events").json()[-1]
    assert (last["event_type"], last["actor"]) == ("status_changed", "system")
    assert note in last["payload"]["note"]
    assert client.get(f"{URL}/{incident_id}/remediations").json() == []
    start(client, incident_id)  # a person can still ask again


def test_a_refused_answer_is_explained_and_asked_for_again(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    investigation = start(client, report(client))
    model = ScriptedModel(answer(supports=("E999",)), answer())
    run(session_factory, model=model)
    result = read(client, investigation)
    assert result["outcome"] == "supported"
    assert [call["refused"] for call in result["model_calls"]] == [
        "There is no evidence called E999.",
        None,
    ]
    assert "There is no evidence called E999." in model.prompts[1]


def test_when_every_answer_is_refused_a_person_takes_over_with_the_evidence(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    run(session_factory, model=ScriptedModel(*["not JSON"] * DEFAULT_LIMITS.questions))
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.ANSWER_REFUSED)
    assert (result["outcome"], result["hypotheses"]) == (None, [])
    assert result["evidence"]
    assert len(result["model_calls"]) == DEFAULT_LIMITS.questions
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "escalated"


def test_at_a_limit_it_stops_with_the_evidence_and_a_person_takes_over(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    model = ScriptedModel(answer())
    run(session_factory, model=model, limits=Limits(tokens=100))
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.LIMIT_REACHED)
    assert result["detail"] == (
        "The investigation reached its limit on tokens. The evidence was kept."
    )
    assert result["evidence"]
    assert (model.prompts, result["model_calls"]) == ([], [])
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "escalated"


def test_the_cost_of_each_question_is_stored(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    class Priced(ScriptedModel):
        def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
            return Decimal("0.0123")

    investigation = start(client, report(client))
    run(session_factory, model=Priced(answer()))
    assert [call["cost_usd"] for call in read(client, investigation)["model_calls"]] == [0.0123]


def test_without_a_model_the_evidence_is_kept_and_it_can_be_tried_again(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    away = ModelUnavailableError("The AI model did not answer in time.")
    run(session_factory, model=ScriptedModel(away))
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.MODEL_UNAVAILABLE)
    assert result["detail"] == "The AI model did not answer in time. The evidence was kept."
    [call] = result["model_calls"]  # a question counts, also without an answer
    assert call["refused"] == "The AI model did not answer in time."
    assert result["evidence"]
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "investigating"
    start(client, incident_id)


def test_words_from_a_model_that_the_database_refuses_are_replaced(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    investigation = start(client, report(client))
    twice = answer(supports=(QUEUE, PAUSED, PAUSED), explanation="It was\x00 paused.")
    run(session_factory, model=ScriptedModel(twice))
    [hypothesis] = read(client, investigation)["hypotheses"]
    assert hypothesis["explanation"] == "It was\ufffd paused."
    assert hypothesis["supports"] == [QUEUE, PAUSED]


class WatchingModel(ScriptedModel):
    """Does something while the model would be thinking."""

    def __init__(self, given: str, meanwhile: Callable[[], None]) -> None:
        super().__init__(given)
        self._meanwhile = meanwhile

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        self._meanwhile()
        return super().ask(system, prompt, schema, seconds)


@pytest.mark.parametrize("given", [answer("unknown", ()), answer("traffic_surge"), answer()])
def test_a_person_who_acts_while_the_model_is_thinking_is_not_overruled(
    client: TestClient, session_factory: sessionmaker[Session], given: str
) -> None:
    incident_id = report(client)
    investigation = start(client, incident_id)
    person = Caller.person(UUID(investigation["requester"]["id"]))

    def resolve() -> None:
        with session_factory() as session:
            version = session.get_one(Incident, UUID(incident_id)).version
            transition_incident(
                session, UUID(incident_id), IncidentStatus.RESOLVED, person, version
            )

    run(session_factory, model=WatchingModel(given, resolve))
    assert read(client, investigation)["hypotheses"]
    assert client.get(f"{URL}/{incident_id}").json()["status"] == "resolved"
    assert client.get(f"{URL}/{incident_id}/remediations").json() == []


def test_no_database_connection_is_held_while_the_model_is_thinking(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    start(client, report(client))
    engine = session_factory.kw["bind"]
    in_use: list[int] = []
    run(
        session_factory,
        model=WatchingModel(answer(), lambda: in_use.append(engine.pool.checkedout())),
    )
    assert in_use == [0]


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

        assert not save_evidence(session, job, [])
        late = Answer.model_validate_json(answer())
        assert not complete(session, job, late, Outcome.SUPPORTED)
    result = read(client, investigation)
    assert (result["status"], result["end_reason"]) == ("failed", EndReason.INTERRUPTED)
    start(client, incident_id)  # nothing is left blocking another attempt


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE evidence SET content = 'x'",
        "DELETE FROM evidence",
        "UPDATE hypotheses SET cause = 'x'",
        "DELETE FROM hypothesis_evidence",
        "DELETE FROM model_calls",
    ],
)
def test_evidence_and_diagnosis_cannot_be_changed(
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
