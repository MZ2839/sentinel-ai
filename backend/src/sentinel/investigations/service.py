"""Investigation use cases. Each function that changes data commits once."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, NotFoundError
from sentinel.evidence.items import EvidenceItem
from sentinel.incidents.models import EventType, Incident
from sentinel.incidents.service import change_status, commit_change, get_incident, record_event
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.investigations.models import (
    EndReason,
    Evidence,
    Investigation,
    InvestigationStatus,
)

TIME_LIMIT = timedelta(minutes=3)


class Job(NamedTuple):
    """What the worker needs, copied so that no database connection is held while it works."""

    investigation_id: UUID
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
        investigation.id, now, f"{incident.title}\n{incident.description}", incident.service_id
    )
    session.commit()
    return job


def complete(session: Session, investigation_id: UUID, items: Sequence[EvidenceItem]) -> bool:
    """Save the evidence and the result together. Return False if it was too late."""
    investigation = _lock_running(session, investigation_id)
    if investigation is None:
        return False
    investigation.evidence = [
        Evidence(number=number, **item._asdict()) for number, item in enumerate(items, start=1)
    ]
    _finish(session, investigation, InvestigationStatus.COMPLETED)
    session.commit()
    return True


def fail(session: Session, investigation_id: UUID, reason: EndReason, detail: str) -> bool:
    """Record why there is no result. The incident stays as it is, so a person can try again."""
    investigation = _lock_running(session, investigation_id)
    if investigation is None:
        return False
    _finish(session, investigation, InvestigationStatus.FAILED, reason, detail)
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
    payload = {"investigation_id": str(investigation.id), "status": status, "reason": reason}
    record_event(
        session, investigation.incident_id, EventType.INVESTIGATION_FINISHED, SYSTEM, payload
    )
