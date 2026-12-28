"""Database tables for monitored services, incidents and incident timelines."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sentinel.auth.models import User
from sentinel.core.db import Base, text_enum, utc_now
from sentinel.incidents.state_machine import Actor, IncidentStatus, allowed_transitions


class Severity(StrEnum):
    P1 = "p1"  # critical
    P2 = "p2"  # high
    P3 = "p3"  # medium
    P4 = "p4"  # low


class Category(StrEnum):
    AVAILABILITY = "availability"
    PERFORMANCE = "performance"
    ERRORS = "errors"
    CAPACITY = "capacity"
    CONFIGURATION = "configuration"
    OTHER = "other"


class EventType(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    STATUS_CHANGED = "status_changed"
    INVESTIGATION_STARTED = "investigation_started"
    INVESTIGATION_FINISHED = "investigation_finished"
    REPAIR_SUGGESTED = "repair_suggested"
    REPAIR_APPROVED = "repair_approved"
    REPAIR_REJECTED = "repair_rejected"
    REPAIR_EXPIRED = "repair_expired"
    REPAIR_FINISHED = "repair_finished"
    REPAIR_MEASURED = "repair_measured"


class MonitoredService(Base):
    """A part of the demonstration company that an incident can affect."""

    __tablename__ = "services"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (Index(None, "status", "severity", "opened_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[Severity] = mapped_column(text_enum(Severity, "severity"))
    status: Mapped[IncidentStatus] = mapped_column(
        text_enum(IncidentStatus, "status"), default=IncidentStatus.OPEN
    )
    category: Mapped[Category | None] = mapped_column(text_enum(Category, "category"))
    service_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), index=True
    )
    # Empty for incidents reported by the system, or before login existed.
    reported_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column()
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    service: Mapped[MonitoredService | None] = relationship(lazy="joined")
    reporter: Mapped[User | None] = relationship(lazy="joined")

    # Optimistic locking: every UPDATE includes "WHERE version = <the one we read>" and
    # increments it. If someone else saved first, no row matches and SQLAlchemy raises.
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012

    @property
    def reference(self) -> str:
        return f"INC-{self.number:05d}"

    @property
    def allowed_transitions(self) -> list[IncidentStatus]:
        """States an operator can choose next, for showing the right buttons."""
        return allowed_transitions(self.status, Actor.OPERATOR)


class IncidentEvent(Base):
    """One entry in an incident's timeline. A database trigger blocks changes and deletion."""

    __tablename__ = "incident_events"
    __table_args__ = (
        Index(None, "incident_id", "id"),
        CheckConstraint("user_id IS NULL OR actor = 'operator'", name="system_has_no_user"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    event_type: Mapped[EventType] = mapped_column(text_enum(EventType, "event_type"))
    actor: Mapped[Actor] = mapped_column(text_enum(Actor, "actor"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User | None] = relationship(lazy="joined")
