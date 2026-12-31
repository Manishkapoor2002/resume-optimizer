"""GeneratedDocument ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import ResumeProject
    from app.db.models.version import ResumeVersion


class GeneratedDocument(UUIDTimestampMixin, Base):
    """Phase 8 rendered PDF artifact and quality check report."""

    __tablename__ = "generated_documents"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False
    )
    structured_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    markdown_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)

    template_id: Mapped[str] = mapped_column(String(50), nullable=False)
    page_size: Mapped[str] = mapped_column(String(20), default="letter", nullable=False)
    ats_mode: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pdf_path: Mapped[str] = mapped_column(String(500), nullable=False)
    qa_report_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    qa_status: Mapped[str] = mapped_column(String(20), default="passed", nullable=False)

    project: Mapped["ResumeProject"] = relationship(back_populates="generated_documents")
    version: Mapped["ResumeVersion"] = relationship(back_populates="generated_documents")
