"""Request and response shapes for repairs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

from sentinel.incidents.schemas import Note, PersonOut
from sentinel.remediation.checks import TITLES
from sentinel.remediation.models import Decision, ExecutionStatus, RequestStatus


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    request_hash: str = Field(
        description="The `request_hash` of the request that you read. It proves what you agreed to."
    )
    note: Note | None = None


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: Decision
    decider: PersonOut
    request_hash: str
    note: str | None
    decided_at: datetime


class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    check_key: str
    observed: list[float]
    passed: bool

    @computed_field
    @property
    def title(self) -> str:
        """The key itself for a check that has left the catalogue since."""
        return TITLES.get(self.check_key, self.check_key)


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: ExecutionStatus
    changed: bool | None
    detail: str | None
    started_at: datetime | None
    finished_at: datetime | None
    verifications: list[VerificationOut]


class RemediationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    investigation_id: UUID
    action: str
    title: str
    effect: str | None
    target: str
    parameters: dict[str, Any]
    request_hash: str
    status: RequestStatus
    created_at: datetime
    expires_at: datetime
    approval: ApprovalOut | None
    execution: ExecutionOut | None
