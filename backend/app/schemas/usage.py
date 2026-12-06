"""Stub schemas for downstream Phase 2-9 modules."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AIUsageLogResponse(BaseModel):
    """Serialized AI token usage telemetry record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None
    task_type: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: int
    success: bool
    error_code: str | None
    created_at: datetime
