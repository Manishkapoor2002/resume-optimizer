"""ResumeVersion ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.generated import GeneratedDocument
    from app.db.models.job import JobDescription
    from app.db.models.project import ResumeProject
    from app.db.models.score import ResumeScore


class ResumeVersion(UUIDTimestampMixin, Base):
    """Phase 7 rewritten resume version (general or job-specific)."""

    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("project_id", "version_number", name="uq_project_version"),)

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_description_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_descriptions.id", ondelete="SET NULL"), nullable=True
    )
    parent_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    structured_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    markdown_content: Mapped[str] = mapped_column(Text, nullable=False)
    change_summary_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    approval_status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["ResumeProject"] = relationship(back_populates="versions")
    job_description: Mapped["JobDescription | None"] = relationship(back_populates="versions")
    generated_documents: Mapped[list["GeneratedDocument"]] = relationship(
        back_populates="version", cascade="all, delete-orphan", passive_deletes=True
    )
    scores: Mapped[list["ResumeScore"]] = relationship(back_populates="version")
