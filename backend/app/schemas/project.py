"""ResumeProject Pydantic schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.base import WorkflowStage


class ProjectCreate(BaseModel):
    """Payload to create a new resume optimization project."""

    title: str = Field(min_length=1, max_length=200)
    target_role: str | None = Field(default=None, max_length=200)
    target_seniority: str | None = Field(default=None, max_length=50)


class ProjectUpdate(BaseModel):
    """Payload to update mutable project metadata."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    target_role: str | None = Field(default=None, max_length=200)
    target_seniority: str | None = Field(default=None, max_length=50)


class ProjectResponse(BaseModel):
    """Serialized project representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    title: str
    target_role: str | None
    target_seniority: str | None
    current_stage: WorkflowStage
    is_analysis_stale: bool
    is_score_stale: bool
    privacy_acknowledged_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """List wrapper for projects."""

    projects: list[ProjectResponse]
    total: int
