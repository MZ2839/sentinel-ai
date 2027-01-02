"""Incident use cases.

Each function that changes data commits once, so a change and its timeline event are saved
together or not at all.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from sentinel.core.errors import NotFoundError, VersionConflictError
from sentinel.incidents.models import EventType, Incident, IncidentEvent, MonitoredService
from sentinel.incidents.schemas import IncidentCreate, IncidentQuery, IncidentSort, IncidentUpdate
from sentinel.incidents.state_machine import Caller, IncidentStatus, ensure_transition

_ORDERINGS = {
    IncidentSort.NEWEST: (Incident.opened_at.desc(), Incident.number.desc()),
    IncidentSort.OLDEST: (Incident.opened_at, Incident.number),
    IncidentSort.SEVERITY: (Incident.severity, Incident.opened_at.desc(), Incident.number.desc()),
}


def list_services(session: Session) -> Sequence[MonitoredService]:
    return session.scalars(select(MonitoredService).order_by(MonitoredService.slug)).all()


def create_incident(session: Session, data: IncidentCreate, caller: Caller) -> Incident:
    incident = Incident(
        title=data.title,
        description=data.description,
        severity=data.severity,
        category=data.category,
        service=_find_service(session, data.service),
        reported_by=caller.user_id,
    )
    session.add(incident)
    session.flush()  # assigns the ID that the event needs
    record_event(session, incident.id, EventType.CREATED, caller, {"severity": data.severity})
    commit_change(session)
    return incident


def get_incident(session: Session, incident_id: UUID) -> Incident:
    incident = session.get(Incident, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} does not exist.")
    return incident


def lock_incident(session: Session, incident_id: UUID) -> Incident:
    """Make other changes to this incident wait, and read it as it is now.

    Lock it before anything that belongs to it. If everyone does, nobody waits forever.
    """
    lock = {"key_share": True, "of": Incident}
    return session.get_one(Incident, incident_id, with_for_update=lock, populate_existing=True)


def list_incidents(session: Session, query: IncidentQuery) -> tuple[Sequence[Incident], int]:
    """Return one page of matching incidents and the total number of matches."""
    statement = select(Incident)
    if query.status:
        statement = statement.where(Incident.status.in_(query.status))
    if query.severity:
        statement = statement.where(Incident.severity.in_(query.severity))
    if query.service:
        statement = statement.where(Incident.service.has(MonitoredService.slug == query.service))
    if query.search:
        statement = statement.where(
            or_(
                Incident.title.icontains(query.search, autoescape=True),
                Incident.description.icontains(query.search, autoescape=True),
            )
        )

    matching_ids = statement.with_only_columns(Incident.id).subquery()
    total = session.scalar(select(func.count()).select_from(matching_ids)) or 0
    page = statement.order_by(*_ORDERINGS[query.sort]).limit(query.limit).offset(query.offset)
    return session.scalars(page).all(), total


def list_events(session: Session, incident_id: UUID) -> Sequence[IncidentEvent]:
    get_incident(session, incident_id)
    return session.scalars(
        select(IncidentEvent)
        .where(IncidentEvent.incident_id == incident_id)
        .order_by(IncidentEvent.id)
    ).all()


def update_incident(
    session: Session, incident_id: UUID, data: IncidentUpdate, caller: Caller
) -> Incident:
    incident = get_incident(session, incident_id)
    _check_version(incident, data.version)

    changes: dict[str, Any] = {}
    if data.severity is not None and data.severity != incident.severity:
        changes["severity"] = {"from": incident.severity, "to": data.severity}
        incident.severity = data.severity
    if "category" in data.model_fields_set and data.category != incident.category:
        changes["category"] = {"from": incident.category, "to": data.category}
        incident.category = data.category
    if "service" in data.model_fields_set:
        current = incident.service.slug if incident.service else None
        if data.service != current:
            changes["service"] = {"from": current, "to": data.service}
            incident.service = _find_service(session, data.service)

    if changes:
        record_event(session, incident.id, EventType.UPDATED, caller, {"changes": changes})
        commit_change(session)
    return incident


def transition_incident(
    session: Session,
    incident_id: UUID,
    target: IncidentStatus,
    caller: Caller,
    expected_version: int,
    note: str | None = None,
) -> Incident:
    incident = get_incident(session, incident_id)
    _check_version(incident, expected_version)
    change_status(session, incident, target, caller, note)
    commit_change(session)
    return incident


def change_status(
    session: Session,
    incident: Incident,
    target: IncidentStatus,
    caller: Caller,
    note: str | None = None,
) -> None:
    """Move an incident and record it, without saving. The caller saves it with other changes."""
    ensure_transition(incident.status, target, caller.actor)

    previous = incident.status
    incident.status = target
    if target is IncidentStatus.RESOLVED:
        incident.resolved_at = datetime.now(UTC)
    elif target is IncidentStatus.CLOSED:
        incident.closed_at = datetime.now(UTC)
    elif target is IncidentStatus.INVESTIGATING:
        incident.resolved_at = None  # reopened

    payload = {"from": previous, "to": target, "note": note}
    record_event(session, incident.id, EventType.STATUS_CHANGED, caller, payload)


def _find_service(session: Session, slug: str | None) -> MonitoredService | None:
    if slug is None:
        return None
    service = session.scalar(select(MonitoredService).where(MonitoredService.slug == slug))
    if service is None:
        raise NotFoundError(f"Service '{slug}' does not exist.")
    return service


def _check_version(incident: Incident, expected: int) -> None:
    """Catch changes made between the client reading the incident and sending its request."""
    if incident.version != expected:
        raise VersionConflictError(
            f"{incident.reference} has changed since you read it. Reload it and try again."
        )


def record_event(
    session: Session,
    incident_id: UUID,
    event_type: EventType,
    caller: Caller,
    payload: dict[str, Any],
) -> None:
    session.add(
        IncidentEvent(
            incident_id=incident_id,
            event_type=event_type,
            actor=caller.actor,
            user_id=caller.user_id,
            payload=payload,
        )
    )


def commit_change(session: Session) -> None:
    """Commit, also catching changes made by a request running at the same moment."""
    try:
        session.commit()
    except StaleDataError as error:
        session.rollback()
        raise VersionConflictError(
            "The incident was changed by another request. Reload it and try again."
        ) from error
