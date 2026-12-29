"""Database tables for repairs. Suggested, approved, carried out and verified are four records.

None of them implies the next, so a repair that was carried out never looks like one that worked.
"""

import json
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sentinel.auth.models import User
from sentinel.core.db import Base, text_enum, utc_now
from sentinel.remediation.catalogue import ACTIONS, Action


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"  # the incident moved on before anyone decided


class RemediationRequest(Base):
    """A repair that was suggested. It may be carried out only after a person approves it."""

    __tablename__ = "remediation_requests"
    __table_args__ = (
        Index(
            "uq_remediation_requests_one_pending",
            "incident_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(None, "incident_id", "created_at"),
        Index(None, "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    investigation_id: Mapped[UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT"), unique=True
    )
    # Plain text, so that an old request can still be read after the catalogue changes.
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(64))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[RequestStatus] = mapped_column(
        text_enum(RequestStatus, "status"), default=RequestStatus.PENDING
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    approval: Mapped["Approval | None"] = relationship(lazy="selectin")
    execution: Mapped["RemediationExecution | None"] = relationship(lazy="selectin")

    @property
    def request_hash(self) -> str:
        """Covers everything that a person agrees to, so changing any of it changes this.

        It is worked out each time and never stored here. The approval keeps its own copy.
        """
        agreed = {
            "request": str(self.id),
            "incident": str(self.incident_id),
            "action": self.action,
            "target": self.target,
            "parameters": self.parameters,
            "expires_at": self.expires_at.astimezone(UTC).isoformat(),
        }
        return sha256(json.dumps(agreed, sort_keys=True).encode()).hexdigest()

    @property
    def title(self) -> str:
        return ACTIONS[Action(self.action)].title if self.action in set(Action) else self.action

    @property
    def effect(self) -> str | None:
        return ACTIONS[Action(self.action)].effect if self.action in set(Action) else None


class Decision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class Approval(Base):
    """What a person decided. A database trigger blocks changes and deletion."""

    __tablename__ = "approvals"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Unique, so that the database itself refuses a second decision.
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("remediation_requests.id", ondelete="RESTRICT"), unique=True
    )
    decided_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decision: Mapped[Decision] = mapped_column(text_enum(Decision, "decision"))
    request_hash: Mapped[str] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    decider: Mapped[User] = relationship(lazy="selectin")


class ExecutionStatus(StrEnum):
    QUEUED = "queued"
    REFUSED = "refused"  # the approval did not hold when it was checked again
    STARTED = "started"
    DONE = "done"  # it was carried out. This does not say that it helped.
    FAILED = "failed"  # it was not carried out
    UNKNOWN = "unknown"  # it may or may not have been carried out


class RemediationExecution(Base):
    """One attempt to carry out an approved repair. The queued rows are also the job queue."""

    __tablename__ = "remediation_executions"
    __table_args__ = (
        Index(None, "status", "created_at"),
        CheckConstraint("(status = 'done') = (changed IS NOT NULL)", name="done_says_what_changed"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Unique, so that the database itself refuses to carry out one request twice.
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("remediation_requests.id", ondelete="RESTRICT"), unique=True
    )
    status: Mapped[ExecutionStatus] = mapped_column(
        text_enum(ExecutionStatus, "status"), default=ExecutionStatus.QUEUED
    )
    changed: Mapped[bool | None] = mapped_column()
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    verifications: Mapped[list["Verification"]] = relationship(
        lazy="selectin", order_by="Verification.check_key"
    )


class Verification(Base):
    """One thing that was measured after a repair. A trigger blocks changes and deletion."""

    __tablename__ = "verifications"
    __table_args__ = (UniqueConstraint("execution_id", "check_key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("remediation_executions.id", ondelete="RESTRICT")
    )
    check_key: Mapped[str] = mapped_column(String(64))
    observed: Mapped[list[float]] = mapped_column(JSONB)
    passed: Mapped[bool] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
