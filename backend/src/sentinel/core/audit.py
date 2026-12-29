"""The audit log: security-relevant activity across the whole system.

`incident_events` tells the story of one incident. This records who signed in, who was refused,
and who approved what. A database trigger blocks changes and deletion.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from sentinel.core.db import Base, utc_now


class AuditAction(StrEnum):
    USER_CREATED = "user_created"
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    LOGGED_OUT = "logged_out"
    REPAIR_APPROVED = "repair_approved"
    REPAIR_REJECTED = "repair_rejected"
    REPAIR_STARTED = "repair_started"
    REPAIR_REFUSED = "repair_refused"


class AuditEntry(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index(None, "action", "object_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # Empty when nobody is signed in, such as a failed login.
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Plain text and not a constrained list, because later phases add many more actions.
    action: Mapped[str] = mapped_column(String(64))
    object_type: Mapped[str] = mapped_column(String(64))
    object_id: Mapped[str] = mapped_column(String(254))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


def record(
    session: Session,
    action: AuditAction,
    object_type: str,
    object_id: str,
    actor_id: UUID | None = None,
    **payload: Any,
) -> None:
    """Add an entry. It is saved when the caller commits, together with the change it describes."""
    session.add(
        AuditEntry(
            action=action,
            object_type=object_type,
            object_id=object_id,
            actor_id=actor_id,
            payload=payload,
        )
    )
