"""ResumeScore ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import ResumeProject
    from app.db.models.version import ResumeVersion


class ResumeScore(UUIDTimestampMixin, Base):
    """Persisted Phase 4 and Phase 9 100-point resume evaluation."""

    __tablename__ = "resume_scores"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("resume_versions.id", ondelete="SET NULL"), nullable=True
    )
    evaluation_target: Mapped[str] = mapped_column(String(20), default="original", nullable=False)
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    categories_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    reviewer_perspectives_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    full_report_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    project: Mapped["ResumeProject"] = relationship(back_populates="scores")
    version: Mapped["ResumeVersion | None"] = relationship(back_populates="scores")
