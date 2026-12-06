"""Settings and OpenRouter connection testing schemas."""

from pydantic import BaseModel, Field


class TaskModelInfo(BaseModel):
    """Resolved model and generation parameters for a single AI task."""

    task: str
    model: str
    is_override: bool
    temperature: float


class ModelRegistryResponse(BaseModel):
    """Response schema for GET /api/v1/settings/models."""

    api_key_configured: bool
    base_url: str
    default_model: str
    timeout_seconds: int
    max_retries: int
    tasks: list[TaskModelInfo]


class OpenRouterTestRequest(BaseModel):
    """Optional overrides when testing OpenRouter connectivity."""

    model: str | None = Field(default=None, max_length=150)


class OpenRouterTestResponse(BaseModel):
    """Result of testing the centralized OpenRouter client."""

    success: bool
    model_tested: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    message: str
