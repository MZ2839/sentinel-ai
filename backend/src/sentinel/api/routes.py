"""HTTP routes. They translate between HTTP and the incident service and hold no rules."""

from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from sentinel.api.dependencies import SessionDep, require
from sentinel.auth.permissions import Permission
from sentinel.incidents import service
from sentinel.incidents.schemas import (
    IncidentCreate,
    IncidentEventOut,
    IncidentOut,
    IncidentPage,
    IncidentQuery,
    IncidentUpdate,
    ServiceOut,
    TransitionRequest,
)
from sentinel.incidents.state_machine import Actor

log = structlog.get_logger()


health = APIRouter(prefix="/health", tags=["health"])
incidents = APIRouter(
    prefix="/api/v1", tags=["incidents"], dependencies=[Depends(require(Permission.VIEW))]
)
MANAGE = [Depends(require(Permission.MANAGE_INCIDENTS))]


@health.get("/live")
def live() -> dict[str, str]:
    """The process is running."""
    return {"status": "ok"}


@health.get("/ready")
def ready(session: SessionDep, response: Response) -> dict[str, str]:
    """The process can reach its database."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        log.warning("database_unreachable", error_type=type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}


@incidents.get("/services", response_model=list[ServiceOut])
def list_services(session: SessionDep) -> object:
    return service.list_services(session)


@incidents.post(
    "/incidents",
    response_model=IncidentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=MANAGE,
)
def create_incident(session: SessionDep, data: IncidentCreate) -> object:
    return service.create_incident(session, data, Actor.OPERATOR)


@incidents.get("/incidents", response_model=IncidentPage)
def list_incidents(session: SessionDep, query: Annotated[IncidentQuery, Query()]) -> object:
    items, total = service.list_incidents(session, query)
    return {"items": items, "total": total, "limit": query.limit, "offset": query.offset}


@incidents.get("/incidents/{incident_id}", response_model=IncidentOut)
def get_incident(session: SessionDep, incident_id: UUID) -> object:
    return service.get_incident(session, incident_id)


@incidents.patch("/incidents/{incident_id}", response_model=IncidentOut, dependencies=MANAGE)
def update_incident(session: SessionDep, incident_id: UUID, data: IncidentUpdate) -> object:
    return service.update_incident(session, incident_id, data, Actor.OPERATOR)


@incidents.post(
    "/incidents/{incident_id}/transitions", response_model=IncidentOut, dependencies=MANAGE
)
def transition_incident(session: SessionDep, incident_id: UUID, data: TransitionRequest) -> object:
    return service.transition_incident(
        session, incident_id, data.status, Actor.OPERATOR, data.version, data.note
    )


@incidents.get("/incidents/{incident_id}/events", response_model=list[IncidentEventOut])
def list_events(session: SessionDep, incident_id: UUID) -> object:
    return service.list_events(session, incident_id)
