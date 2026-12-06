"""Settings and Gemini connection testing schemas."""

from pydantic import BaseModel, Field


class TaskModelInfo(BaseModel):
    """Resolved Gemini model and generation parameters for a single AI task."""

    task: str
    model: str
    is_override: bool
    temperature: float


class ModelRegistryResponse(BaseModel):
    """Response schema for GET /api/v1/settings/models."""

    api_key_configured: bool
    provider: str = "google-gemini"
    default_model: str
    timeout_seconds: int
    max_retries: int
    tasks: list[TaskModelInfo]


class GeminiTestRequest(BaseModel):
    """Optional model override when testing Gemini API connectivity."""

    model: str | None = Field(default=None, max_length=150)


class GeminiTestResponse(BaseModel):
    """Result of testing the centralized Gemini client."""

    success: bool
    model_tested: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    message: str
