"""Writes reports from records that are made here, so no database is needed."""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from sentinel.auth.models import User
from sentinel.evidence.items import EvidenceKind
from sentinel.incidents.models import EventType, Incident, IncidentEvent, Severity
from sentinel.incidents.state_machine import Actor, IncidentStatus
from sentinel.investigations.diagnosis import Outcome
from sentinel.investigations.models import (
    Citation,
    Evidence,
    Hypothesis,
    Investigation,
    InvestigationStatus,
    ModelCall,
    Stance,
)
from sentinel.remediation.models import (
    Approval,
    Decision,
    ExecutionStatus,
    RemediationExecution,
    RemediationRequest,
    RequestStatus,
    Verification,
)
from sentinel.reports.render import render

NOW = datetime(2026, 12, 31, 9, 30, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
SAM = User(name="Sam")


def an_incident(status: IncidentStatus = IncidentStatus.RESOLVED, **changes: Any) -> Incident:
    values: dict[str, Any] = {
        "id": uuid4(),
        "number": 7,
        "title": "No emails",
        "description": "Bookings work.",
        "severity": Severity.P2,
        "status": status,
        "opened_at": NOW - 10 * MINUTE,
        "reporter": SAM,
    }
    return Incident(**values | changes)


def moved(
    to: IncidentStatus, actor: Actor = Actor.SYSTEM, note: str | None = None
) -> IncidentEvent:
    payload = {"from": IncidentStatus.INVESTIGATING, "to": to, "note": note}
    user = SAM if actor is Actor.OPERATOR else None
    return IncidentEvent(
        event_type=EventType.STATUS_CHANGED, actor=actor, user=user, payload=payload, created_at=NOW
    )


def an_investigation(cause: str = "worker_paused", explanation: str = "See E2.") -> Investigation:
    evidence = [
        Evidence(number=1, kind=EvidenceKind.METRIC, content="Not cited", unusual=False),
        Evidence(number=2, kind=EvidenceKind.LOG, content="It was paused", unusual=True),
    ]
    citation = Citation(evidence=evidence[1], stance=Stance.SUPPORTS)
    return Investigation(
        status=InvestigationStatus.COMPLETED,
        outcome=Outcome.SUPPORTED,
        created_at=NOW,
        evidence=evidence,
        hypotheses=[Hypothesis(rank=1, cause=cause, explanation=explanation, citations=[citation])],
        model_calls=[
            ModelCall(
                model="a-model",
                input_tokens=5000,
                output_tokens=200,
                milliseconds=1500,
                cost_usd=Decimal(0),
                refused=r,
            )
            for r in ("It was cut off.", "It cited E9.", None)
        ],
    )


def a_request(
    status: RequestStatus = RequestStatus.APPROVED, execution: RemediationExecution | None = None
) -> RemediationRequest:
    approval = Approval(decider=SAM, decision=Decision.APPROVED, decided_at=NOW)
    return RemediationRequest(
        action="resume_worker",
        target="notifier-worker",
        status=status,
        created_at=NOW,
        approval=approval if status is RequestStatus.APPROVED else None,
        execution=execution,
    )


def result(incident: Incident, *events: IncidentEvent) -> str:
    text = render(incident, events, [], [], NOW)
    return text.partition("## Result\n\n")[2].partition("\n\n##")[0]


def test_a_measured_recovery_and_a_person_s_word_are_told_apart() -> None:
    incident = an_incident()
    measured = result(incident, moved(IncidentStatus.RESOLVED))
    assert measured.startswith("**Resolved.**")
    assert "measurements" in measured
    said = result(incident, moved(IncidentStatus.RESOLVED, Actor.OPERATOR, "Looks fine."))
    assert said == "**Resolved by Sam.** No measurement confirms it. Looks fine."


@pytest.mark.parametrize(
    ("status", "events", "expected"),
    [
        (IncidentStatus.OPEN, [], "**Not investigated yet.**"),
        (IncidentStatus.CLOSED, [], "**Closed without an investigation.**"),
        (
            IncidentStatus.ESCALATED,
            [moved(IncidentStatus.ESCALATED, note="No permitted repair.")],
            "**Not resolved.** It was handed to a person. No permitted repair.",
        ),
        (
            # Resolved once and then reopened, so the old ending no longer counts.
            IncidentStatus.INVESTIGATING,
            [moved(IncidentStatus.RESOLVED), moved(IncidentStatus.INVESTIGATING, Actor.OPERATOR)],
            "**Not finished.** The incident is investigating.",
        ),
    ],
)
def test_an_incident_that_did_not_end_well_says_so(
    status: IncidentStatus, events: list[IncidentEvent], expected: str
) -> None:
    assert result(an_incident(status), *events) == expected


def test_closing_does_not_hide_how_it_ended() -> None:
    closed = moved(IncidentStatus.CLOSED, Actor.OPERATOR)
    ending = moved(IncidentStatus.RESOLVED, Actor.OPERATOR)
    assert "Resolved by Sam" in result(an_incident(IncidentStatus.CLOSED), ending, closed)


def test_a_diagnosis_is_quoted_with_its_evidence_and_its_limits() -> None:
    text = render(an_incident(), [], [an_investigation()], [], NOW)
    assert "**This does not mean that the diagnosis is right.**" in text
    assert "**Most likely cause: `worker_paused`.** The notification worker was told" in text
    assert "The AI model explained:\n\n> See E2.\n\nSupported by E2." in text
    assert "Evidence collected: 2 pieces. Cited above: 1." in text
    assert text.index("## Timeline") < text.index("## Evidence\n\n### Cited by investigation 1")
    assert "**E2** (log, unusual)\n\n```text\nIt was paused\n```" in text
    assert "Not cited" not in text
    assert (
        "Questions to the model `a-model`: 3. Without an answer that passed the checks: 2." in text
    )
    assert "It read 15,000 tokens and wrote 600, in 4.5 seconds." in text
    assert "cost" not in text  # a local model has none


def test_what_an_external_model_cost_is_shown() -> None:
    found = an_investigation()
    for call in found.model_calls:
        call.cost_usd = Decimal("0.034")
    assert "The estimated cost was US$0.1020." in render(an_incident(), [], [found], [], NOW)


def test_a_cause_that_has_left_the_list_can_still_be_read() -> None:
    text = render(an_incident(), [], [an_investigation(cause="gremlins")], [], NOW)
    assert "**Most likely cause: `gremlins`.**\n" in text


def test_a_failed_investigation_gives_the_reason() -> None:
    failed = Investigation(
        status=InvestigationStatus.FAILED, detail="Loki was away.", created_at=NOW
    )
    text = render(an_incident(), [], [failed], [], NOW)
    assert "**It failed.** Loki was away." in text
    assert "## Evidence" not in text


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (ExecutionStatus.REFUSED, "It was **refused**"),
        (ExecutionStatus.FAILED, "It was **not carried out**."),
        (ExecutionStatus.UNKNOWN, "It **may or may not** have been carried out."),
        (ExecutionStatus.QUEUED, "It is waiting"),
        (ExecutionStatus.STARTED, "the result is not known yet"),
    ],
)
def test_a_repair_that_did_not_finish_is_not_called_done(
    status: ExecutionStatus, expected: str
) -> None:
    request = a_request(execution=RemediationExecution(status=status))
    text = render(an_incident(), [], [], [request], NOW)
    assert "Sam **approved** it" in text
    assert expected in text
    assert "It was carried out" not in text


def test_a_repair_that_was_done_and_not_measured_says_so() -> None:
    done = RemediationExecution(status=ExecutionStatus.DONE, changed=True)
    assert "**It has not been measured" in render(
        an_incident(), [], [], [a_request(execution=done)], NOW
    )


def test_measurements_that_did_not_pass_stand_out() -> None:
    done = RemediationExecution(status=ExecutionStatus.DONE, changed=True)
    done.verifications = [
        Verification(check_key="queue_drains", observed=[200, 210.5], passed=False),
        Verification(check_key="from_long_ago", observed=[], passed=True),
    ]
    text = render(an_incident(), [], [], [a_request(execution=done)], NOW)
    assert "| The queue is short or shrinking | 200, 210.5 | **No** |" in text
    assert "| `from_long_ago` | Nothing | Yes |" in text


@pytest.mark.parametrize("status", [RequestStatus.EXPIRED, RequestStatus.WITHDRAWN])
def test_a_request_that_nobody_approved_was_not_carried_out(status: RequestStatus) -> None:
    text = render(an_incident(), [], [], [a_request(status)], NOW)
    assert "was not carried out." in text
    assert "approved" not in text


HOSTILE = (
    "![x](https://evil.example/p.png) <img src=x> [ok](http://evil.example)\n"
    "## Result\n**Resolved.** www.evil.example | @someone a@b.example `code`"
)


def test_words_from_outside_cannot_add_links_pictures_or_headings() -> None:
    incident = an_incident(title=HOSTILE, description=HOSTILE)
    escalated = moved(IncidentStatus.ESCALATED, Actor.OPERATOR, HOSTILE)
    text = render(incident, [escalated], [an_investigation(explanation=HOSTILE)], [], NOW)
    active = re.sub(r"\\.", "", text)  # what is left when everything escaped is taken away
    for mark in ("![", "](", "<", "://", "www.", "@"):
        assert mark not in active
    assert text.count("\n## Result\n") == 1
    # The columns of the timeline stay in place.
    [row] = [line for line in text.splitlines() if "Moved it" in line]
    assert row.replace("\\|", "").count("|") == 4


def test_evidence_cannot_end_its_own_code_block() -> None:
    found = an_investigation()
    found.evidence[1].content = "before\n```\n# Not a heading\n````"
    text = render(an_incident(), [], [found], [], NOW)
    assert "`````text\nbefore\n```\n# Not a heading\n````\n`````" in text


def test_every_kind_of_event_can_be_written() -> None:
    data = {
        "from": "open",
        "to": "investigating",
        "status": "done",
        "action": "resume_worker",
        "worked": False,
        "changes": {"severity": {"from": "p3", "to": "p1"}, "service": {"from": None, "to": "x"}},
    }
    events = [
        IncidentEvent(event_type=kind, actor=Actor.SYSTEM, payload=data, created_at=NOW)
        for kind in EventType
    ]
    timeline = render(an_incident(), events, [], [], NOW).partition("## Timeline")[2]
    assert timeline.count("| Sentinel AI |") == len(EventType)
    assert "Changed severity from p3 to p1, service from none to x" in timeline
    assert "Measured the repair `resume_worker`: it did not work" in timeline


def test_times_are_in_utc_and_say_how_long_it_took() -> None:
    incident = an_incident(resolved_at=NOW - 10 * MINUTE + timedelta(minutes=61, seconds=5))
    text = render(incident, [], [], [], NOW)
    assert "| Reported at | 2026-12-31 09:20:00 UTC |" in text
    assert "after 1 hour 1 minute |" in text
