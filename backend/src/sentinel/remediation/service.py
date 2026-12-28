"""Repair use cases. Each function that changes data commits once, except `suggest`.

The rules about approval are here and in the database. Nothing outside this file can move a repair
forward.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sentinel.core.audit import AuditAction, record
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, NotFoundError
from sentinel.incidents.models import EventType, Incident
from sentinel.incidents.service import change_status, get_incident, lock_incident, record_event
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.remediation.catalogue import ACTIONS, Action
from sentinel.remediation.models import (
    Approval,
    Decision,
    RemediationExecution,
    RemediationRequest,
    RequestStatus,
)

# Long enough to read the evidence. The situation may have changed after that.
APPROVAL_TIME = timedelta(minutes=15)


def suggest(
    session: Session, incident: Incident, investigation_id: UUID, action: Action, now: datetime
) -> None:
    """Ask for approval, without saving. The caller saves it together with the diagnosis."""
    older = select(RemediationRequest).where(
        RemediationRequest.incident_id == incident.id,
        RemediationRequest.status == RequestStatus.PENDING,
    )
    for request in session.scalars(older):
        request.status = RequestStatus.WITHDRAWN
    session.flush()  # only one may be pending for each incident

    request = RemediationRequest(
        id=uuid4(),
        incident_id=incident.id,
        investigation_id=investigation_id,
        action=action,
        target=ACTIONS[action].target,
        parameters={},
        expires_at=now + APPROVAL_TIME,
    )
    session.add(request)
    _record(session, request, EventType.REPAIR_SUGGESTED, SYSTEM)
    change_status(session, incident, IncidentStatus.AWAITING_APPROVAL, SYSTEM)


def get_request(session: Session, request_id: UUID) -> RemediationRequest:
    request = session.get(RemediationRequest, request_id)
    if request is None:
        raise NotFoundError(f"Remediation request {request_id} does not exist.")
    return request


def list_requests(session: Session, incident_id: UUID) -> Sequence[RemediationRequest]:
    """Newest first."""
    get_incident(session, incident_id)
    return session.scalars(
        select(RemediationRequest)
        .where(RemediationRequest.incident_id == incident_id)
        .order_by(RemediationRequest.created_at.desc())
    ).all()


def decide(
    session: Session,
    request_id: UUID,
    decision: Decision,
    seen_hash: str,
    caller: Caller,
    note: str | None = None,
) -> RemediationRequest:
    """Record what a person decided about one exact request.

    An approval, the queued repair and the new status are saved together or not at all.
    """
    if caller.user_id is None:
        raise ValueError("Only a person can decide.")
    incident = lock_incident(session, get_request(session, request_id).incident_id)
    request = session.get_one(RemediationRequest, request_id, with_for_update=True)
    if request.status is not RequestStatus.PENDING:
        raise ConflictError(f"This request is already {request.status}.")
    if utc_now() >= request.expires_at:
        raise ConflictError("This request has expired. Start another investigation.")
    if incident.status is not IncidentStatus.AWAITING_APPROVAL:
        raise ConflictError(f"{incident.reference} is no longer waiting for approval.")
    if seen_hash != request.request_hash:
        raise ConflictError("This is not the request that you read. Reload it and try again.")

    approval = Approval(decided_by=caller.user_id, decision=decision, request_hash=seen_hash)
    approval.note = note
    request.approval = approval
    if decision is Decision.APPROVED:
        request.status = RequestStatus.APPROVED
        request.execution = RemediationExecution()
        _record(session, request, EventType.REPAIR_APPROVED, caller)
        change_status(session, incident, IncidentStatus.REMEDIATING, SYSTEM)
        audit = AuditAction.REPAIR_APPROVED
    else:
        request.status = RequestStatus.REJECTED
        _record(session, request, EventType.REPAIR_REJECTED, caller)
        change_status(session, incident, IncidentStatus.INVESTIGATING, SYSTEM, note)
        audit = AuditAction.REPAIR_REJECTED
    record(
        session,
        audit,
        "remediation_request",
        str(request.id),
        caller.user_id,
        repair=request.action,
        target=request.target,
        request_hash=seen_hash,
    )
    session.commit()
    return request


def close_unanswered(session: Session, now: datetime) -> int:
    """End requests that nobody can approve any more. Return how many there were."""
    unanswered = session.execute(
        select(RemediationRequest.id, RemediationRequest.incident_id)
        .join(Incident)
        .where(
            RemediationRequest.status == RequestStatus.PENDING,
            or_(
                RemediationRequest.expires_at <= now,
                Incident.status != IncidentStatus.AWAITING_APPROVAL,
            ),
        )
    ).all()
    session.rollback()  # each one is then locked and saved alone
    for request_id, incident_id in unanswered:
        incident = lock_incident(session, incident_id)
        request = session.get_one(RemediationRequest, request_id, with_for_update=True)
        if request.status is RequestStatus.PENDING:  # someone may have decided just now
            if incident.status is IncidentStatus.AWAITING_APPROVAL:
                request.status = RequestStatus.EXPIRED
                _record(session, request, EventType.REPAIR_EXPIRED, SYSTEM)
                note = "Nobody approved the repair in time."
                change_status(session, incident, IncidentStatus.INVESTIGATING, SYSTEM, note)
            else:
                request.status = RequestStatus.WITHDRAWN
        session.commit()
    return len(unanswered)


def _record(
    session: Session,
    request: RemediationRequest,
    event_type: EventType,
    caller: Caller,
    **details: object,
) -> None:
    payload = {"request_id": str(request.id), "action": request.action, "target": request.target}
    record_event(session, request.incident_id, event_type, caller, payload | details)
