"""HTTP routes. They translate between HTTP and the incident service and hold no rules."""

from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from sentinel.api.dependencies import SessionDep, require
from sentinel.auth.models import User
from sentinel.auth.permissions import Permission
from sentinel.core.db import utc_now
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
from sentinel.incidents.state_machine import Caller
from sentinel.investigations import service as investigations
from sentinel.investigations.schemas import InvestigationDetail, InvestigationOut
from sentinel.remediation import service as remediation
from sentinel.remediation.schemas import DecisionRequest, RemediationOut
from sentinel.reports.service import write_report

log = structlog.get_logger()


health = APIRouter(prefix="/health", tags=["health"])
incidents = APIRouter(
    prefix="/api/v1", tags=["incidents"], dependencies=[Depends(require(Permission.VIEW))]
)
# A route with a parameter of this type accepts only people who may change incidents.
IncidentManager = Annotated[User, Depends(require(Permission.MANAGE_INCIDENTS))]
ActionApprover = Annotated[User, Depends(require(Permission.APPROVE_ACTIONS))]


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


@incidents.post("/incidents", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(session: SessionDep, user: IncidentManager, data: IncidentCreate) -> object:
    return service.create_incident(session, data, Caller.person(user.id))


@incidents.get("/incidents", response_model=IncidentPage)
def list_incidents(session: SessionDep, query: Annotated[IncidentQuery, Query()]) -> object:
    items, total = service.list_incidents(session, query)
    return {"items": items, "total": total, "limit": query.limit, "offset": query.offset}


@incidents.get("/incidents/{incident_id}", response_model=IncidentOut)
def get_incident(session: SessionDep, incident_id: UUID) -> object:
    return service.get_incident(session, incident_id)


@incidents.patch("/incidents/{incident_id}", response_model=IncidentOut)
def update_incident(
    session: SessionDep, user: IncidentManager, incident_id: UUID, data: IncidentUpdate
) -> object:
    return service.update_incident(session, incident_id, data, Caller.person(user.id))


@incidents.post("/incidents/{incident_id}/transitions", response_model=IncidentOut)
def transition_incident(
    session: SessionDep, user: IncidentManager, incident_id: UUID, data: TransitionRequest
) -> object:
    return service.transition_incident(
        session, incident_id, data.status, Caller.person(user.id), data.version, data.note
    )


@incidents.get("/incidents/{incident_id}/events", response_model=list[IncidentEventOut])
def list_events(session: SessionDep, incident_id: UUID) -> object:
    return service.list_events(session, incident_id)


@incidents.get("/incidents/{incident_id}/report")
def get_report(session: SessionDep, incident_id: UUID) -> Response:
    """A written report in Markdown. It can be read at any time, also before the end."""
    return Response(write_report(session, incident_id, utc_now()), media_type="text/markdown")


@incidents.post(
    "/incidents/{incident_id}/investigations",
    response_model=InvestigationOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_investigation(session: SessionDep, user: IncidentManager, incident_id: UUID) -> object:
    """Queue an investigation. It is not finished when this returns, so read it again later."""
    return investigations.start_investigation(session, incident_id, Caller.person(user.id))


@incidents.get("/incidents/{incident_id}/investigations", response_model=list[InvestigationOut])
def list_investigations(session: SessionDep, incident_id: UUID) -> object:
    return investigations.list_investigations(session, incident_id)


@incidents.get("/investigations/{investigation_id}", response_model=InvestigationDetail)
def get_investigation(session: SessionDep, investigation_id: UUID) -> object:
    return investigations.get_investigation(session, investigation_id)


@incidents.get("/incidents/{incident_id}/remediations", response_model=list[RemediationOut])
def list_remediations(session: SessionDep, incident_id: UUID) -> object:
    return remediation.list_requests(session, incident_id)


@incidents.get("/remediations/{request_id}", response_model=RemediationOut)
def get_remediation(session: SessionDep, request_id: UUID) -> object:
    return remediation.get_request(session, request_id)


@incidents.post("/remediations/{request_id}/decision", response_model=RemediationOut)
def decide_remediation(
    session: SessionDep, user: ActionApprover, request_id: UUID, data: DecisionRequest
) -> object:
    """Approve or reject one repair. Send back the `request_hash` that you read."""
    return remediation.decide(
        session, request_id, data.decision, data.request_hash, Caller.person(user.id), data.note
    )
