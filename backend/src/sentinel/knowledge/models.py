"""Database tables for runbooks and their sections."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Computed, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sentinel.core.db import Base, text_enum, utc_now
from sentinel.incidents.models import MonitoredService


class DocumentStatus(StrEnum):
    CURRENT = "current"
    RETIRED = "retired"  # never searched, but kept because old evidence may quote it


class KnowledgeDocument(Base):
    """One version of a runbook. A new version is a new row, so old citations stay correct."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint("slug", "version"),
        Index(
            "uq_knowledge_documents_one_current",
            "slug",
            unique=True,
            postgresql_where=text("status = 'current'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column()
    title: Mapped[str] = mapped_column(String(200))
    service_id: Mapped[UUID | None] = mapped_column(ForeignKey("services.id", ondelete="RESTRICT"))
    status: Mapped[DocumentStatus] = mapped_column(text_enum(DocumentStatus, "status"))
    content_hash: Mapped[str] = mapped_column(String(64))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    service: Mapped[MonitoredService | None] = relationship()
    chunks: Mapped[list["DocumentChunk"]] = relationship(order_by="DocumentChunk.position")


class DocumentChunk(Base):
    """One section of a runbook, which is the unit that is searched and cited."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "position"),
        Index(None, "search_text", postgresql_using="gin"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="RESTRICT")
    )
    position: Mapped[int] = mapped_column()
    heading: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # PostgreSQL keeps this in step with the text. A word in a heading counts for more.
    search_text: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', heading), 'A')"
            " || setweight(to_tsvector('english', content), 'D')",
            persisted=True,
        ),
    )
