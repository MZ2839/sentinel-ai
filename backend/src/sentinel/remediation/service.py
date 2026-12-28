"""Repair use cases. Each function that changes data commits once, except `suggest`.

The rules about approval are here and in the database. Nothing outside this file can move a repair
forward.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sentinel.auth.permissions import Permission, is_allowed
from sentinel.core.audit import AuditAction, record
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, NotFoundError
from sentinel.incidents.models import EventType, Incident
from sentinel.incidents.service import change_status, get_incident, lock_incident, record_event
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus
from sentinel.remediation.catalogue import ACTIONS, Action, is_permitted
from sentinel.remediation.checks import Result
from sentinel.remediation.models import (
    Approval,
    Decision,
    ExecutionStatus,
    RemediationExecution,
    RemediationRequest,
    RequestStatus,
    Verification,
)

# Long enough to read the evidence. The situation may have changed after that.
APPROVAL_TIME = timedelta(minutes=15)
# Much longer than one request may take. After this, the worker that started it must have stopped.
CARRYING_OUT_TIME = timedelta(minutes=1)


class Repair(NamedTuple):
    """What the worker needs, copied so that no database connection is held while it works."""

    execution_id: UUID
    incident_id: UUID
    action: Action


class Repaired(NamedTuple):
    """A repair that was carried out and still has to be measured."""

    execution_id: UUID
    incident_id: UUID
    action: Action
    repaired_at: datetime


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
    _audit(session, audit, request, caller.user_id)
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


def claim_next(session: Session, now: datetime) -> Repair | None:
    """Take the approved repair that has waited longest, after checking the approval again.

    It is saved as started before anything is asked for. If the worker then stops, the record shows
    that nobody knows the result, and the repair is not repeated.
    """
    execution = session.scalar(
        select(RemediationExecution)
        .where(RemediationExecution.status == ExecutionStatus.QUEUED)
        .order_by(RemediationExecution.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if execution is None:
        session.rollback()
        return None
    request = session.get_one(RemediationRequest, execution.request_id)
    incident = lock_incident(session, request.incident_id)

    problem = _why_not(request, incident, now)
    if problem is None:
        execution.status = ExecutionStatus.STARTED
        execution.started_at = now
        _audit(session, AuditAction.REPAIR_STARTED, request)
        session.commit()
        return Repair(execution.id, incident.id, Action(request.action))
    _finish(session, incident, request, execution, ExecutionStatus.REFUSED, problem)
    _audit(session, AuditAction.REPAIR_REFUSED, request, reason=problem)
    session.commit()
    return None


def _why_not(request: RemediationRequest, incident: Incident, now: datetime) -> str | None:
    """Everything that was true when it was approved has to be true still."""
    approval = request.approval
    if approval is None or approval.decision is not Decision.APPROVED:
        return "Nobody approved this repair."
    if approval.request_hash != request.request_hash:
        return "This is not the repair that was approved."
    if now >= request.expires_at:
        return "The approval expired before the repair could start."
    if not is_allowed(approval.decider.role, Permission.APPROVE_ACTIONS):
        return "The person who approved this may no longer approve repairs."
    if not is_permitted(request.action, request.target, request.parameters):
        return "This repair is no longer permitted."
    if incident.status is not IncidentStatus.REMEDIATING:
        return "The incident has moved on."
    return None


def record_done(session: Session, repair: Repair, changed: bool) -> bool:
    """Save that it was carried out. Return False if it had already been given up on."""
    detail = None if changed else "There was nothing to change, so this is not what was wrong."
    return _end(session, repair.execution_id, ExecutionStatus.DONE, detail, changed)


def record_failure(session: Session, repair: Repair, status: ExecutionStatus, detail: str) -> bool:
    return _end(session, repair.execution_id, status, detail)


def give_up_on_interrupted(session: Session, now: datetime) -> int:
    """End repairs whose worker must have stopped. Return how many there were."""
    abandoned = session.scalars(
        select(RemediationExecution.id).where(
            RemediationExecution.status == ExecutionStatus.STARTED,
            RemediationExecution.started_at < now - CARRYING_OUT_TIME,
        )
    ).all()
    session.rollback()  # each one is then locked and saved alone
    detail = "The worker stopped during the repair, so it may or may not have been carried out."
    return sum(_end(session, each, ExecutionStatus.UNKNOWN, detail) for each in abandoned)


def list_unmeasured(session: Session) -> list[Repaired]:
    """Repairs that changed something, and that nobody has measured yet."""
    rows = session.execute(
        select(RemediationExecution, RemediationRequest)
        .join(RemediationRequest)
        .join(Incident)
        .where(
            RemediationExecution.status == ExecutionStatus.DONE,
            Incident.status == IncidentStatus.VERIFYING,
            ~RemediationExecution.verifications.any(),
        )
        .order_by(RemediationExecution.finished_at)
    ).all()
    return [
        Repaired(execution.id, request.incident_id, Action(request.action), execution.finished_at)
        for execution, request in rows
        if execution.finished_at is not None
    ]


def record_measurements(session: Session, repaired: Repaired, results: Sequence[Result]) -> bool:
    """Save what was measured, and resolve the incident only if every check passed.

    Return False if another worker saved it first.
    """
    incident = lock_incident(session, repaired.incident_id)
    execution = session.get_one(RemediationExecution, repaired.execution_id, with_for_update=True)
    if execution.verifications or incident.status is not IncidentStatus.VERIFYING:
        session.rollback()
        return False
    execution.verifications = [Verification(**result._asdict()) for result in results]
    # An empty list must not count as "everything passed".
    worked = bool(results) and all(result.passed for result in results)
    request = session.get_one(RemediationRequest, execution.request_id)
    _record(session, request, EventType.REPAIR_MEASURED, SYSTEM, worked=worked)
    if worked:
        change_status(session, incident, IncidentStatus.RESOLVED, SYSTEM)
    else:
        failed = ", ".join(result.check_key for result in results if not result.passed)
        note = f"The repair was carried out, but the measurements do not show it worked: {failed}."
        change_status(session, incident, IncidentStatus.ESCALATED, SYSTEM, note)
    session.commit()
    return True


def _end(
    session: Session,
    execution_id: UUID,
    status: ExecutionStatus,
    detail: str | None,
    changed: bool | None = None,
) -> bool:
    execution = session.get_one(RemediationExecution, execution_id)
    request = session.get_one(RemediationRequest, execution.request_id)
    incident = lock_incident(session, request.incident_id)
    execution = session.get_one(RemediationExecution, execution_id, with_for_update=True)
    if execution.status is not ExecutionStatus.STARTED:
        session.rollback()
        return False
    execution.changed = changed
    _finish(session, incident, request, execution, status, detail)
    session.commit()
    return True


def _finish(
    session: Session,
    incident: Incident,
    request: RemediationRequest,
    execution: RemediationExecution,
    status: ExecutionStatus,
    detail: str | None,
) -> None:
    """Only a repair that changed something is worth measuring. Any other goes to a person."""
    execution.status = status
    execution.detail = detail
    execution.finished_at = utc_now()
    _record(
        session,
        request,
        EventType.REPAIR_FINISHED,
        SYSTEM,
        status=status,
        changed=execution.changed,
    )
    if incident.status is IncidentStatus.REMEDIATING:
        target = IncidentStatus.VERIFYING if execution.changed else IncidentStatus.ESCALATED
        change_status(session, incident, target, SYSTEM, detail)


def _audit(
    session: Session,
    action: AuditAction,
    request: RemediationRequest,
    actor_id: UUID | None = None,
    **details: object,
) -> None:
    record(
        session,
        action,
        "remediation_request",
        str(request.id),
        actor_id,
        repair=request.action,
        target=request.target,
        request_hash=request.request_hash,
        **details,
    )


def _record(
    session: Session,
    request: RemediationRequest,
    event_type: EventType,
    caller: Caller,
    **details: object,
) -> None:
    payload = {"request_id": str(request.id), "action": request.action, "target": request.target}
    record_event(session, request.incident_id, event_type, caller, payload | details)
