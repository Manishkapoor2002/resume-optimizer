"""AIUsageLog ORM model."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import ResumeProject
    from app.db.models.user import User


class AIUsageLog(UUIDTimestampMixin, Base):
    """Token usage and latency telemetry for centralized Gemini API calls."""

    __tablename__ = "ai_usage_logs"

    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    task_type: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)

    user: Mapped["User | None"] = relationship(back_populates="ai_usage_logs")
    project: Mapped["ResumeProject | None"] = relationship(back_populates="ai_usage_logs")
