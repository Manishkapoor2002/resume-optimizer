"""Base SQLAlchemy model, mixins, and workflow stage enum."""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def generate_uuid() -> str:
    """Return a string UUID4 identifier."""
    return str(uuid.uuid4())


class WorkflowStage(enum.StrEnum):
    """Canonical project workflow stages across Phases 1-9."""

    CREATED = "created"
    UPLOADED = "uploaded"
    PARSED = "parsed"
    ANALYZED = "analyzed"
    SCORED = "scored"
    FEEDBACK = "feedback"
    JD_MATCHED = "jd_matched"
    REWRITTEN = "rewritten"
    EXPORTED = "exported"
    EVALUATED = "evaluated"


class Base(DeclarativeBase):
    """Declarative base for all ORM entities."""


class UUIDTimestampMixin:
    """Mixin providing UUID primary key and UTC created/updated timestamps."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
