"""Application configuration using Pydantic Settings with fail-closed security validation."""

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_SECRET_DEFAULTS = {
    "",
    "change-me",
    "change-me-in-production-use-at-least-32-random-bytes",
    "secret",
    "dev-secret",
}
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Resume Optimizer"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Server & Proxies
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    cors_origin_regex: str | None = None
    trusted_proxies: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["127.0.0.1"]
    )
    serve_frontend: bool = False
    frontend_dist_dir: Path = Path("../frontend/dist")

    # Authentication & Session Security
    auth_secret_key: str = ""
    access_token_expire_minutes: int = 30
    session_cookie_name: str = "ro_access_token"
    csrf_cookie_name: str = "ro_csrf_token"
    session_cookie_secure: bool | None = None
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    admin_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/resume_optimizer.db"
    database_echo: bool = False

    # Storage & Validation Limits
    storage_path: Path = Path("./storage")
    max_file_size_mb: int = 10
    max_request_body_bytes: int = 12 * 1024 * 1024
    max_prompt_chars: int = 60_000
    max_upload_pages: int = 25
    max_extracted_chars: int = 60_000
    allowed_extensions: Annotated[set[str], NoDecode] = Field(
        default_factory=lambda: {".pdf", ".docx", ".txt", ".md"}
    )

    # Rate Limits & Quotas
    rate_limit_auth_per_minute: int = 20
    rate_limit_ai_per_minute: int = 30
    rate_limit_general_per_minute: int = 120
    ai_daily_user_quota: int = 100

    # Email / Password Reset (Resend HTTPS API)
    frontend_url: str = "http://localhost:5173"
    resend_api_key: str = ""
    email_from: str = "Resume Optimizer <onboarding@resend.dev>"
    password_reset_token_expire_minutes: int = 15

    # Google Gemini API (Backend-only)
    gemini_api_key: str = ""
    gemini_timeout_seconds: int = 60
    gemini_max_retries: int = 3

    # Gemini Task Models (blank falls back to gemini_default_model)
    gemini_default_model: str = "gemini-3.5-flash-lite"
    gemini_extraction_model: str = "gemini-3.5-flash-lite"
    gemini_jd_matching_model: str = "gemini-3-flash-preview"
    gemini_analysis_model: str = "gemini-3-flash-preview"
    gemini_scoring_model: str = "gemini-3.5-flash-lite"
    gemini_evaluation_model: str = "gemini-3-flash-preview"
    gemini_feedback_model: str = "gemini-3-flash-preview"
    gemini_rewrite_model: str = "gemini-3-flash-preview"
    ai_thinking_level: Literal["MINIMAL", "LOW", "MEDIUM", "HIGH"] = "LOW"

    # NVIDIA Nemotron API (Backend-only)
    nemotron_api_key: str = ""
    nemotron_base_url: str = "https://integrate.api.nvidia.com/v1"
    nemotron_timeout_seconds: int = 60
    nemotron_max_retries: int = 3

    # Nemotron Task Models (blank falls back to nemotron_default_model)
    nemotron_default_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    nemotron_extraction_model: str = ""
    nemotron_jd_matching_model: str = ""
    nemotron_analysis_model: str = ""
    nemotron_scoring_model: str = ""
    nemotron_evaluation_model: str = ""
    nemotron_feedback_model: str = ""
    nemotron_rewrite_model: str = ""

    # AI Provider Selection (per-task override via env: AI_<TASK>_PROVIDER)
    ai_default_provider: Literal["gemini", "nemotron"] = "gemini"

    # AI Generation Parameters
    ai_temperature_extraction: float = 0.0
    ai_temperature_jd_matching: float = 0.2
    ai_temperature_analysis: float = 1.0
    ai_temperature_scoring: float = 0.0
    ai_temperature_evaluation: float = 1.0
    ai_temperature_feedback: float = 0.2
    ai_temperature_rewrite: float = 1.0

    # External Tools
    tesseract_cmd: str = "tesseract"
    spacy_model: str = "en_core_web_sm"

    # Fonts
    fonts_dir: Path = Path("./app/assets/fonts")

    @field_validator("storage_path", "fonts_dir", "frontend_dist_dir", mode="before")
    @classmethod
    def resolve_path(cls, v: str | Path) -> Path:
        """Resolve relative paths to absolute paths."""
        if isinstance(v, str):
            v = Path(v)
        return v.resolve()

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        """Parse and validate explicit CORS origins, rejecting wildcards."""
        origins: list[str]
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped:
                raise ValueError("CORS_ORIGINS cannot be empty.")
            if stripped.startswith("["):
                loaded = json.loads(stripped)
                if not isinstance(loaded, list):
                    raise ValueError("CORS_ORIGINS JSON must be an array of origin URLs.")
                origins = [str(origin).strip() for origin in loaded if str(origin).strip()]
            else:
                origins = [origin.strip() for origin in stripped.split(",") if origin.strip()]
        else:
            origins = [str(origin).strip() for origin in v if str(origin).strip()]

        if not origins:
            raise ValueError("CORS_ORIGINS must include at least one explicit origin.")
        for origin in origins:
            if "*" in origin:
                raise ValueError(
                    "Wildcard '*' is forbidden in CORS_ORIGINS when credentials are enabled."
                )
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"Invalid CORS origin '{origin}': must start with http/https.")
        return origins

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def parse_trusted_proxies(cls, v: str | list[str]) -> list[str]:
        """Parse trusted reverse-proxy IPs from JSON array or comma-separated string."""
        if isinstance(v, str):
            stripped = v.strip()
            if stripped.startswith("["):
                loaded = json.loads(stripped)
                return [str(item).strip() for item in loaded if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return v

    @field_validator("admin_emails", mode="before")
    @classmethod
    def parse_admin_emails(cls, v: str | list[str]) -> list[str]:
        """Parse lowercase admin email allowlist from JSON array or comma-separated string."""
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                loaded = json.loads(stripped)
                return [str(item).strip().lower() for item in loaded if str(item).strip()]
            return [item.strip().lower() for item in stripped.split(",") if item.strip()]
        return [str(item).strip().lower() for item in v if str(item).strip()]

    @property
    def cookie_secure(self) -> bool:
        """Use Secure cookies automatically in production unless explicitly overridden."""
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.app_env == "production"

    @property
    def effective_auth_secret(self) -> str:
        """Return configured signing secret in production or ephemeral secret in dev/test."""
        cleaned = self.auth_secret_key.strip()
        if cleaned and cleaned not in _INSECURE_SECRET_DEFAULTS:
            return cleaned
        if self.app_env == "production":
            raise ValueError("AUTH_SECRET_KEY must be a strong non-default secret in production.")
        return _EPHEMERAL_DEV_SECRET

    def validate_runtime_security(self) -> None:
        """Fail closed at startup if production security invariants are violated."""
        if self.app_env != "production":
            return
        if self.debug:
            raise ValueError("DEBUG must be false in production.")
        cleaned = self.auth_secret_key.strip()
        if cleaned in _INSECURE_SECRET_DEFAULTS or len(cleaned) < 32:
            raise ValueError(
                "AUTH_SECRET_KEY must be set to >= 32 characters without defaults in production."
            )
        if not self.cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be enabled in production.")

    @property
    def gemini_configured(self) -> bool:
        """Check if Gemini API key is configured."""
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def nemotron_configured(self) -> bool:
        """Check if Nemotron API key is configured."""
        return bool(self.nemotron_api_key and self.nemotron_api_key.strip())

    def get_model_for_task(self, task: str, provider: str | None = None) -> str:
        """Get the configured model for a specific task and provider."""
        active_provider = provider or self.ai_default_provider

        if active_provider == "nemotron":
            task_models = {
                "extraction": self.nemotron_extraction_model,
                "analysis": self.nemotron_analysis_model,
                "scoring": self.nemotron_scoring_model,
                "feedback": self.nemotron_feedback_model,
                "jd_matching": self.nemotron_jd_matching_model,
                "rewrite": self.nemotron_rewrite_model,
                "evaluation": self.nemotron_evaluation_model,
            }
            model = task_models.get(task, "").strip()
            return model if model else self.nemotron_default_model

        # Default to Gemini
        task_models = {
            "extraction": self.gemini_extraction_model,
            "analysis": self.gemini_analysis_model,
            "scoring": self.gemini_scoring_model,
            "feedback": self.gemini_feedback_model,
            "jd_matching": self.gemini_jd_matching_model,
            "rewrite": self.gemini_rewrite_model,
            "evaluation": self.gemini_evaluation_model,
        }
        model = task_models.get(task, "").strip()
        return model if model else self.gemini_default_model

    def get_temperature_for_task(self, task: str) -> float:
        """Get the temperature for a specific task."""
        temperatures = {
            "extraction": self.ai_temperature_extraction,
            "analysis": self.ai_temperature_analysis,
            "scoring": self.ai_temperature_scoring,
            "feedback": self.ai_temperature_feedback,
            "jd_matching": self.ai_temperature_jd_matching,
            "rewrite": self.ai_temperature_rewrite,
            "evaluation": self.ai_temperature_evaluation,
        }
        return temperatures.get(task, 0.0)

    def get_provider_for_task(self, task: str) -> str:
        """Get the configured provider for a specific task."""
        # Check for task-specific provider override via env
        import os

        env_key = f"AI_{task.upper()}_PROVIDER"
        if env_key in os.environ:
            return os.environ[env_key].strip().lower()
        return self.ai_default_provider


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
