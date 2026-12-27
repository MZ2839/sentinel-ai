"""Response shapes for investigations."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from sentinel.evidence.items import EvidenceKind
from sentinel.incidents.schemas import PersonOut
from sentinel.investigations.models import EndReason, InvestigationStatus


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    kind: EvidenceKind
    source_ref: str
    content: str
    unusual: bool


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    status: InvestigationStatus
    end_reason: EndReason | None
    detail: str | None
    requester: PersonOut | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class InvestigationDetail(InvestigationOut):
    evidence: list[EvidenceOut]
