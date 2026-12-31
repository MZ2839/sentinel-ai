"""Investigation use cases. Each function that changes data commits once."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from sentinel.core.db import storable, utc_now
from sentinel.core.errors import ConflictError, NotFoundError
from sentinel.evidence.items import EvidenceItem
from sentinel.incidents.models import EventType, Incident
from sentinel.incidents.service import (
    change_status,
    commit_change,
    get_incident,
    lock_incident,
    record_event,
)
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.investigations.diagnosis import Answer, Attempt, Outcome
from sentinel.investigations.models import (
    Citation,
    EndReason,
    Evidence,
    Hypothesis,
    Investigation,
    InvestigationStatus,
    ModelCall,
    Stance,
)
from sentinel.remediation.catalogue import REPAIRS
from sentinel.remediation.service import suggest

TIME_LIMIT = timedelta(minutes=3)
# A working worker stops itself before then, so that it can still save why.
WORKING_TIME = TIME_LIMIT - timedelta(seconds=20)

_NEEDS_A_PERSON = {
    Outcome.UNSUPPORTED: "The likely cause is not supported by both a metric and a log.",
    Outcome.UNKNOWN: "The cause could not be found from the evidence.",
}


class Job(NamedTuple):
    """What the worker needs, copied so that no database connection is held while it works."""

    investigation_id: UUID
    incident_id: UUID
    started_at: datetime
    report: str
    service_id: UUID | None


def start_investigation(session: Session, incident_id: UUID, caller: Caller) -> Investigation:
    """Queue an investigation. The worker picks it up."""
    incident = get_incident(session, incident_id)
    reference = incident.reference
    if incident.status is not IncidentStatus.INVESTIGATING:
        change_status(session, incident, IncidentStatus.INVESTIGATING, caller)
    investigation = Investigation(id=uuid4(), incident_id=incident.id, requested_by=caller.user_id)
    session.add(investigation)
    payload = {"investigation_id": str(investigation.id)}
    record_event(session, incident.id, EventType.INVESTIGATION_STARTED, caller, payload)
    try:
        commit_change(session)
    except IntegrityError as error:
        # Decided by the database, because two requests could both check first and find nothing.
        session.rollback()
        raise ConflictError(f"{reference} is already being investigated.") from error
    return investigation


def get_investigation(session: Session, investigation_id: UUID) -> Investigation:
    investigation = session.get(Investigation, investigation_id)
    if investigation is None:
        raise NotFoundError(f"Investigation {investigation_id} does not exist.")
    return investigation


def list_investigations(session: Session, incident_id: UUID) -> Sequence[Investigation]:
    """Newest first."""
    get_incident(session, incident_id)
    return session.scalars(
        select(Investigation)
        .where(Investigation.incident_id == incident_id)
        .order_by(Investigation.created_at.desc())
        .options(selectinload(Investigation.requester))
    ).all()


def claim_next(session: Session, now: datetime) -> Job | None:
    """Take the investigation that has waited longest."""
    investigation = session.scalar(
        select(Investigation)
        .where(Investigation.status == InvestigationStatus.QUEUED)
        .order_by(Investigation.created_at)
        .limit(1)
        # Another worker claiming at the same moment skips this row and takes the next one.
        .with_for_update(skip_locked=True)
    )
    if investigation is None:
        session.rollback()
        return None
    investigation.status = InvestigationStatus.RUNNING
    investigation.started_at = now
    incident = session.get_one(Incident, investigation.incident_id)
    job = Job(
        investigation.id,
        incident.id,
        now,
        f"{incident.title}\n{incident.description}",
        incident.service_id,
    )
    session.commit()
    return job


def save_evidence(session: Session, job: Job, items: Sequence[EvidenceItem]) -> bool:
    """Save it before asking the model, so that people have it even if there is no diagnosis.

    Return False if it was too late.
    """
    investigation = _lock_running(session, job.investigation_id)
    if investigation is None:
        return False
    investigation.evidence = [
        Evidence(number=number, **item._asdict()) for number, item in enumerate(items, start=1)
    ]
    session.commit()
    return True


def record_attempt(session: Session, job: Job, attempt: Attempt) -> None:
    """Saved one at a time, so that a refused answer still counts if the worker then stops."""
    session.add(ModelCall(investigation_id=job.investigation_id, **attempt._asdict()))
    session.commit()


def complete(session: Session, job: Job, answer: Answer, outcome: Outcome) -> bool:
    """Save the causes, the outcome and what happens next. Return False if it was too late.

    A repair is looked up from the cause. The model is not asked for one.
    """
    incident = lock_incident(session, job.incident_id)
    investigation = _lock_running(session, job.investigation_id)
    if investigation is None:
        return False
    evidence = {item.label: item.id for item in investigation.evidence}
    investigation.hypotheses = [
        Hypothesis(
            rank=rank,
            cause=proposal.cause,
            explanation=storable(proposal.explanation.strip()),
            citations=[
                Citation(evidence_id=evidence[name], stance=stance)
                for stance, names in (
                    (Stance.SUPPORTS, proposal.supports),
                    (Stance.CONTRADICTS, proposal.contradicts),
                )
                for name in dict.fromkeys(names)  # a model may repeat itself
            ],
        )
        for rank, proposal in enumerate(answer.causes, start=1)
    ]
    investigation.outcome = outcome
    _finish(session, investigation, InvestigationStatus.COMPLETED)
    repair = REPAIRS.get(answer.causes[0].cause)
    if outcome is not Outcome.SUPPORTED:
        _escalate(session, incident, _NEEDS_A_PERSON[outcome])
    elif repair is None:
        _escalate(session, incident, "There is no permitted repair for this cause.")
    elif incident.status is IncidentStatus.INVESTIGATING:
        suggest(session, incident, investigation.id, repair, utc_now())
    session.commit()
    return True


def fail(session: Session, job: Job, reason: EndReason, detail: str) -> bool:
    """Record why there is no result.

    The incident stays as it is, so that a person can try again. If the model was asked and had no
    good answer, or a limit was reached, trying again is unlikely to help, so the incident goes to
    a person.
    """
    incident = lock_incident(session, job.incident_id)
    investigation = _lock_running(session, job.investigation_id)
    if investigation is None:
        return False
    _finish(session, investigation, InvestigationStatus.FAILED, reason, detail)
    if reason in {EndReason.ANSWER_REFUSED, EndReason.LIMIT_REACHED}:
        _escalate(session, incident, detail)
    session.commit()
    return True


def fail_interrupted(session: Session, now: datetime) -> int:
    """Give up on investigations whose worker must have stopped. Return how many there were."""
    abandoned = session.scalars(
        select(Investigation)
        .where(
            Investigation.status == InvestigationStatus.RUNNING,
            Investigation.started_at < now - TIME_LIMIT,
        )
        .with_for_update(skip_locked=True)
    ).all()
    for investigation in abandoned:
        detail = "The worker stopped or took too long. Start another investigation."
        _finish(session, investigation, InvestigationStatus.FAILED, EndReason.INTERRUPTED, detail)
    session.commit()
    return len(abandoned)


def _escalate(session: Session, incident: Incident, note: str) -> None:
    """Hand the incident to a person, unless someone has moved it on in the meantime."""
    if incident.status is IncidentStatus.INVESTIGATING:
        change_status(session, incident, IncidentStatus.ESCALATED, SYSTEM, note)


def _lock_running(session: Session, investigation_id: UUID) -> Investigation | None:
    """A slow worker may find that its investigation was given up on. Its result is dropped."""
    investigation = session.get_one(Investigation, investigation_id, with_for_update=True)
    if investigation.status is InvestigationStatus.RUNNING:
        return investigation
    session.rollback()
    return None


def _finish(
    session: Session,
    investigation: Investigation,
    status: InvestigationStatus,
    reason: EndReason | None = None,
    detail: str | None = None,
) -> None:
    investigation.status = status
    investigation.end_reason = reason
    investigation.detail = detail
    investigation.finished_at = utc_now()
    payload = {
        "investigation_id": str(investigation.id),
        "status": status,
        "reason": reason,
        "outcome": investigation.outcome,
    }
    record_event(
        session, investigation.incident_id, EventType.INVESTIGATION_FINISHED, SYSTEM, payload
    )
