"""ResumeProject ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin, WorkflowStage

if TYPE_CHECKING:
    from app.db.models.analysis import ResumeAnalysis
    from app.db.models.document import ResumeDocument
    from app.db.models.feedback import ResumeFeedback
    from app.db.models.generated import GeneratedDocument
    from app.db.models.job import JobDescription
    from app.db.models.score import ResumeScore
    from app.db.models.usage import AIUsageLog
    from app.db.models.user import User
    from app.db.models.version import ResumeVersion


class ResumeProject(UUIDTimestampMixin, Base):
    """Top-level resume optimization project scoped to an owner user."""

    __tablename__ = "resume_projects"

    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    target_role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    target_seniority: Mapped[str | None] = mapped_column(String(50), nullable=True)
    current_stage: Mapped[WorkflowStage] = mapped_column(
        Enum(WorkflowStage, values_callable=lambda enum_cls: [e.value for e in enum_cls]),
        default=WorkflowStage.CREATED,
        nullable=False,
    )
    is_analysis_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_score_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    privacy_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    documents: Mapped[list["ResumeDocument"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    analyses: Mapped[list["ResumeAnalysis"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    scores: Mapped[list["ResumeScore"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    feedbacks: Mapped[list["ResumeFeedback"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    job_descriptions: Mapped[list["JobDescription"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    versions: Mapped[list["ResumeVersion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    generated_documents: Mapped[list["GeneratedDocument"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    ai_usage_logs: Mapped[list["AIUsageLog"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    owner: Mapped["User"] = relationship(back_populates="projects")
