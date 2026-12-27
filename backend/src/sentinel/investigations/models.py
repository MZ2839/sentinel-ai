"""Database tables for investigations and the evidence they collect."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sentinel.auth.models import User
from sentinel.core.db import Base, text_enum, utc_now
from sentinel.evidence.items import EvidenceKind


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EndReason(StrEnum):
    """Why an investigation failed."""

    SOURCE_UNAVAILABLE = "evidence_source_unavailable"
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
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    requested_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[InvestigationStatus] = mapped_column(
        text_enum(InvestigationStatus, "status"), default=InvestigationStatus.QUEUED
    )
    end_reason: Mapped[EndReason | None] = mapped_column(text_enum(EndReason, "end_reason"))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Also the moment that the evidence describes.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requester: Mapped[User | None] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(order_by="Evidence.number")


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
        """Short, because a model has to copy it exactly when it cites this."""
        return f"E{self.number}"
