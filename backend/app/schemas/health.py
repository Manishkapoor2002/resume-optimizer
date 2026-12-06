"""Health and system capabilities Pydantic schemas."""

from pydantic import BaseModel


class SystemCapabilities(BaseModel):
    """Runtime availability of native document/NLP tools."""

    tesseract_available: bool
    weasyprint_available: bool
    spacy_model_loaded: bool


class GeminiStatus(BaseModel):
    """Non-secret Google Gemini API configuration summary."""

    api_key_configured: bool
    provider: str = "google-gemini"
    default_model: str
    task_models: dict[str, str]


class HealthResponse(BaseModel):
    """Response schema for GET /api/v1/health."""

    status: str
    app_name: str
    app_version: str
    database_connected: bool
    foreign_keys_enabled: bool
    gemini: GeminiStatus
    capabilities: SystemCapabilities
