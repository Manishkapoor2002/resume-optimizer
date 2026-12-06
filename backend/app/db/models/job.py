"""JobDescription ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import ResumeProject
    from app.db.models.version import ResumeVersion


class JobDescription(UUIDTimestampMixin, Base):
    """Target job description and Phase 6 matching analysis."""

    __tablename__ = "job_descriptions"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), default="pasted", nullable=False)
    parsed_requirements_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    match_results_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    alignment_score: Mapped[int | None] = mapped_column(Integer, nullable=True)

    project: Mapped["ResumeProject"] = relationship(back_populates="job_descriptions")
    versions: Mapped[list["ResumeVersion"]] = relationship(back_populates="job_description")
