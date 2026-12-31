"""Response shapes for investigations."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, computed_field

from sentinel.evidence.items import EvidenceKind
from sentinel.incidents.schemas import PersonOut
from sentinel.investigations.causes import MEANINGS, Cause
from sentinel.investigations.diagnosis import Outcome
from sentinel.investigations.models import EndReason, InvestigationStatus


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    kind: EvidenceKind
    source_ref: str
    content: str
    unusual: bool


class HypothesisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cause: str
    explanation: str
    supports: list[str]
    contradicts: list[str]

    @computed_field
    @property
    def meaning(self) -> str | None:
        """None for a cause that has left the list since."""
        return MEANINGS[Cause(self.cause)] if self.cause in set(Cause) else None


class ModelCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model: str
    prompt_version: int
    input_tokens: int
    output_tokens: int
    milliseconds: int
    cost_usd: float
    refused: str | None


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    status: InvestigationStatus
    end_reason: EndReason | None
    detail: str | None
    outcome: Outcome | None
    requester: PersonOut | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class InvestigationDetail(InvestigationOut):
    hypotheses: list[HypothesisOut]
    model_calls: list[ModelCallOut]
    evidence: list[EvidenceOut]
