"""Pydantic schemas for Phase 7 resume rewriting, versioning, and approval."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.document import ParsedResume

ApprovalStatus = Literal["draft", "approved"]
RegenerableSection = Literal[
    "professional_summary",
    "skills",
    "experience",
    "projects",
    "education",
    "certifications",
    "achievements",
]


class ChangeSummaryItem(BaseModel):
    """Traceable record explaining one resume improvement made during rewriting."""

    section: str = Field(min_length=1)
    item_id: str = Field(default="general", min_length=1)
    original_content: str
    revised_content: str
    reason: str
    improvement_achieved: str


class RewriteAIOutput(BaseModel):
    """Structured full-resume output returned by OpenRouter."""

    structured_json: ParsedResume
    change_summary: list[ChangeSummaryItem] = Field(default_factory=list)


class GenerateRewriteRequest(BaseModel):
    """Request to generate a complete rewritten resume version."""

    job_description_id: str | None = None
    include_pending_proposals: bool = False


class UpdateVersionContentRequest(BaseModel):
    """Synchronized edit request from either structured form or Markdown editor."""

    mode: Literal["structured", "markdown"]
    structured_json: ParsedResume | None = None
    markdown_content: str | None = None

    @model_validator(mode="after")
    def _validate_mode_payload(self) -> "UpdateVersionContentRequest":
        if self.mode == "structured" and self.structured_json is None:
            raise ValueError("structured_json is required when mode is 'structured'.")
        if self.mode == "markdown" and not (
            self.markdown_content and self.markdown_content.strip()
        ):
            raise ValueError("markdown_content is required when mode is 'markdown'.")
        return self


class RegenerateSectionRequest(BaseModel):
    """Request to regenerate a single resume section while preserving all other edits."""

    section: RegenerableSection
    item_id: str | None = None
    instructions: str | None = Field(default=None, max_length=500)


class ResumeVersionResponse(BaseModel):
    """API response schema for a rewritten resume version."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version_number: int
    job_description_id: str | None
    parent_version_id: str | None
    structured_json: ParsedResume
    markdown_content: str
    change_summary: list[ChangeSummaryItem]
    approval_status: ApprovalStatus
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(cls, record: Any) -> "ResumeVersionResponse":
        """Build typed response from ResumeVersion ORM model."""
        return cls(
            id=record.id,
            project_id=record.project_id,
            version_number=record.version_number,
            job_description_id=record.job_description_id,
            parent_version_id=record.parent_version_id,
            structured_json=ParsedResume.model_validate(record.structured_json),
            markdown_content=record.markdown_content,
            change_summary=[
                ChangeSummaryItem.model_validate(item)
                for item in (record.change_summary_json or [])
            ],
            approval_status=record.approval_status,
            approved_at=record.approved_at,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class ResumeVersionListResponse(BaseModel):
    """List wrapper for resume versions."""

    versions: list[ResumeVersionResponse]
    total: int
