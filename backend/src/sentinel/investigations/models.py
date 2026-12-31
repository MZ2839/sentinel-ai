"""Database tables for investigations, their evidence and the causes that were proposed."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sentinel.auth.models import User
from sentinel.core.db import Base, text_enum, utc_now
from sentinel.evidence.items import EvidenceKind, label
from sentinel.investigations.diagnosis import Outcome


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EndReason(StrEnum):
    """Why an investigation failed."""

    SOURCE_UNAVAILABLE = "evidence_source_unavailable"
    MODEL_UNAVAILABLE = "model_unavailable"
    ANSWER_REFUSED = "answer_refused"  # no answer from the model passed the checks in time
    LIMIT_REACHED = "limit_reached"  # one more question could have gone past a limit
    INTERRUPTED = "interrupted"  # the worker stopped, or took too long
    INTERNAL_ERROR = "internal_error"


class Investigation(Base):
    """One attempt to explain an incident. The rows that are queued are also the job queue."""

    __tablename__ = "investigations"
    __table_args__ = (
        Index(
            "uq_investigations_one_active",
            "incident_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index(None, "incident_id", "created_at"),
        Index(None, "status", "created_at"),
        CheckConstraint(
            "(status = 'failed') = (end_reason IS NOT NULL)", name="failure_has_a_reason"
        ),
        # Investigations from before there was a diagnosis are completed and have no outcome.
        CheckConstraint(
            "outcome IS NULL OR status = 'completed'", name="outcome_only_when_completed"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    requested_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[InvestigationStatus] = mapped_column(
        text_enum(InvestigationStatus, "status"), default=InvestigationStatus.QUEUED
    )
    end_reason: Mapped[EndReason | None] = mapped_column(text_enum(EndReason, "end_reason"))
    detail: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[Outcome | None] = mapped_column(text_enum(Outcome, "outcome"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Also the moment that the evidence describes.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requester: Mapped[User | None] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(order_by="Evidence.number")
    hypotheses: Mapped[list["Hypothesis"]] = relationship(order_by="Hypothesis.rank")
    model_calls: Mapped[list["ModelCall"]] = relationship(order_by="ModelCall.created_at")


class Evidence(Base):
    """One fact, exactly as it was collected. A database trigger blocks changes and deletion."""

    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("investigation_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    number: Mapped[int] = mapped_column()
    kind: Mapped[EvidenceKind] = mapped_column(text_enum(EvidenceKind, "kind"))
    source_ref: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    unusual: Mapped[bool] = mapped_column()
    # Stops a runbook section from being deleted while evidence quotes it.
    chunk_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="RESTRICT")
    )

    @property
    def label(self) -> str:
        return label(self.number)


class Stance(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"


class Hypothesis(Base):
    """A cause that the model proposed. The first one is the diagnosis. It cannot be changed."""

    __tablename__ = "hypotheses"
    __table_args__ = (UniqueConstraint("investigation_id", "rank"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    rank: Mapped[int] = mapped_column()
    # Plain text, so that an old diagnosis can still be read after the list of causes changes.
    cause: Mapped[str] = mapped_column(String(64))
    explanation: Mapped[str] = mapped_column(Text)

    citations: Mapped[list["Citation"]] = relationship(lazy="selectin")

    @property
    def supports(self) -> list[str]:
        return self._cited(Stance.SUPPORTS)

    @property
    def contradicts(self) -> list[str]:
        return self._cited(Stance.CONTRADICTS)

    def _cited(self, stance: Stance) -> list[str]:
        return [
            label(n)
            for n in sorted(c.evidence.number for c in self.citations if c.stance is stance)
        ]


class Citation(Base):
    """Links a cause to evidence. A foreign key means that it cannot cite what does not exist."""

    __tablename__ = "hypothesis_evidence"

    hypothesis_id: Mapped[UUID] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="RESTRICT"), primary_key=True
    )
    evidence_id: Mapped[UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="RESTRICT"), primary_key=True
    )
    stance: Mapped[Stance] = mapped_column(text_enum(Stance, "stance"))

    evidence: Mapped[Evidence] = relationship(lazy="joined")


class ModelCall(Base):
    """What one question to a model cost. The question and the answer are not kept."""

    __tablename__ = "model_calls"
    __table_args__ = (Index(None, "investigation_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[int] = mapped_column()
    input_tokens: Mapped[int] = mapped_column()
    output_tokens: Mapped[int] = mapped_column()
    milliseconds: Mapped[int] = mapped_column()
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), default=Decimal(0))
    refused: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
