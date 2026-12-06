"""ResumeAnalysis ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.document import ResumeDocument
    from app.db.models.project import ResumeProject


class ResumeAnalysis(UUIDTimestampMixin, Base):
    """Persisted Phase 3 deterministic + AI resume analysis report."""

    __tablename__ = "resume_analyses"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_documents.id", ondelete="CASCADE"), nullable=False
    )
    deterministic_signals_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    analysis_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped["ResumeProject"] = relationship(back_populates="analyses")
    document: Mapped["ResumeDocument"] = relationship(back_populates="analyses")
