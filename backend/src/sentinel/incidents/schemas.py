"""Request and response shapes for the incident API."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from sentinel.incidents.models import Category, EventType, Severity
from sentinel.incidents.state_machine import Actor, IncidentStatus

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2_000)]


class _Request(BaseModel):
    # Reject unknown fields so that a misspelt name is an error and not silently ignored.
    model_config = ConfigDict(extra="forbid")


class IncidentCreate(_Request):
    title: Title
    description: LongText
    severity: Severity = Severity.P3
    category: Category | None = None
    service: str | None = Field(default=None, description="Service slug")


class IncidentUpdate(_Request):
    """Only the fields that are sent are changed. Sending null clears category or service."""

    version: int = Field(description="The version you last read")
    severity: Severity | None = None
    category: Category | None = None
    service: str | None = None

    @model_validator(mode="after")
    def severity_cannot_be_cleared(self) -> Self:
        if "severity" in self.model_fields_set and self.severity is None:
            raise ValueError("severity cannot be null")
        return self


class TransitionRequest(_Request):
    version: int = Field(description="The version you last read")
    status: IncidentStatus
    note: Note | None = None


class IncidentSort(StrEnum):
    NEWEST = "newest"
    OLDEST = "oldest"
    SEVERITY = "severity"


class IncidentQuery(_Request):
    status: list[IncidentStatus] = []
    severity: list[Severity] = []
    service: str | None = None
    search: str | None = Field(default=None, max_length=200)
    sort: IncidentSort = IncidentSort.NEWEST
    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class _Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ServiceOut(_Response):
    slug: str
    name: str


class PersonOut(_Response):
    """Names only. Email addresses are not needed to read a timeline."""

    id: UUID
    name: str


class IncidentOut(_Response):
    id: UUID
    reference: str
    title: str
    description: str
    severity: Severity
    status: IncidentStatus
    category: Category | None
    service: ServiceOut | None
    reporter: PersonOut | None
    version: int
    opened_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    closed_at: datetime | None
    allowed_transitions: list[IncidentStatus]


class IncidentPage(_Response):
    items: list[IncidentOut]
    total: int
    limit: int
    offset: int


class IncidentEventOut(_Response):
    id: int
    event_type: EventType
    actor: Actor
    user: PersonOut | None
    payload: dict[str, Any]
    created_at: datetime
