"""ResumeDocument ORM model."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.db.models.analysis import ResumeAnalysis
    from app.db.models.project import ResumeProject


class ResumeDocument(UUIDTimestampMixin, Base):
    """Uploaded resume binary metadata, extracted text, and structured JSON."""

    __tablename__ = "resume_documents"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resume_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    extraction_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    enriched_profile_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    processing_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    project: Mapped["ResumeProject"] = relationship(back_populates="documents")
    analyses: Mapped[list["ResumeAnalysis"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
