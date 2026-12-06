"""ResumeFeedback ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import ResumeProject


class ResumeFeedback(UUIDTimestampMixin, Base):
    """Persisted Phase 5 Q&A batches and improvement proposals."""

    __tablename__ = "resume_feedbacks"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    questions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    proposals_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    current_batch: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)

    project: Mapped["ResumeProject"] = relationship(back_populates="feedbacks")
