"""Settings, personal API credentials, and AI connection testing schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.health import SystemCapabilities


class TaskModelInfo(BaseModel):
    """Resolved AI model and generation parameters for a single AI task."""

    task: str
    provider: str
    model: str
    is_override: bool
    temperature: float


class ModelRegistryResponse(BaseModel):
    """Response schema for GET /api/v1/settings/models and key management routes."""

    is_admin_view: bool = False
    api_key_configured: bool
    user_api_key_configured: bool = False
    user_api_key_hint: str | None = None
    user_api_key_updated_at: datetime | None = None
    server_api_key_configured: bool = False
    active_key_source: Literal["user", "server", "none"] = "none"
    provider: str
    default_model: str | None = None
    timeout_seconds: int | None = None
    max_retries: int | None = None
    tasks: list[TaskModelInfo] = Field(default_factory=list)
    gemini_api_key_configured: bool = False
    gemini_user_key_configured: bool = False
    gemini_user_key_hint: str | None = None
    gemini_active_source: Literal["user", "server", "none"] = "none"
    nemotron_api_key_configured: bool = False
    nemotron_user_key_configured: bool = False
    nemotron_user_key_hint: str | None = None
    nemotron_active_source: Literal["user", "server", "none"] = "none"


class AdminSettingsResponse(ModelRegistryResponse):
    """Full system and AI configuration visible exclusively to administrators."""

    database_connected: bool
    foreign_keys_enabled: bool
    capabilities: SystemCapabilities


class UserGeminiKeyRequest(BaseModel):
    """Payload for saving a user-supplied personal Gemini API key."""

    api_key: str = Field(..., min_length=10, max_length=256)

    @field_validator("api_key")
    @classmethod
    def validate_api_key_format(cls, value: str) -> str:
        """Trim surrounding whitespace and reject embedded whitespace or control characters."""
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
            raise ValueError("Gemini API key must be a single continuous token without spaces.")
        if len(cleaned) < 10:
            raise ValueError("Gemini API key looks too short.")
        return cleaned


class UserNemotronKeyRequest(BaseModel):
    """Payload for saving a user-supplied personal Nemotron API key."""

    api_key: str = Field(..., min_length=10, max_length=256)

    @field_validator("api_key")
    @classmethod
    def validate_api_key_format(cls, value: str) -> str:
        """Trim surrounding whitespace and reject embedded whitespace or control characters."""
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
            raise ValueError("Nemotron API key must be a single continuous token without spaces.")
        if len(cleaned) < 10:
            raise ValueError("Nemotron API key looks too short.")
        return cleaned


class AIProviderTestRequest(BaseModel):
    """Optional model/provider override when testing AI API connectivity."""

    provider: Literal["gemini", "nemotron"] = "gemini"
    model: str | None = Field(default=None, max_length=150)


class AIProviderTestResponse(BaseModel):
    """Result of testing an AI provider."""

    success: bool
    provider: str
    model_tested: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    message: str


class UserDefaultProviderRequest(BaseModel):
    """Payload for updating user's default AI provider preference."""

    provider: Literal["gemini", "nemotron"]

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        if value not in ("gemini", "nemotron"):
            raise ValueError("Provider must be 'gemini' or 'nemotron'.")
        return value
