"""Application configuration using Pydantic Settings."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # CORS
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/resume_optimizer.db"
    database_echo: bool = False

    # Storage
    storage_path: Path = Path("./storage")
    max_file_size_mb: int = 10
    allowed_extensions: Annotated[set[str], NoDecode] = Field(
        default_factory=lambda: {".pdf", ".docx", ".txt", ".md"}
    )

    # Google Gemini API (Backend-only)
    gemini_api_key: str = ""
    gemini_timeout_seconds: int = 60
    gemini_max_retries: int = 3

    # Gemini Task Models (blank falls back to gemini_default_model)
    gemini_default_model: str = "gemini-3.5-flash-lite"
    gemini_extraction_model: str = "gemini-3.5-flash-lite"
    gemini_jd_matching_model: str = "gemini-3.8-flash"
    gemini_analysis_model: str = "gemini-4-hydrogen"
    gemini_scoring_model: str = "gemini-decision-1"
    gemini_evaluation_model: str = "gemini-4-hydrogen"
    gemini_feedback_model: str = "gemini-3.8-flash"
    gemini_rewrite_model: str = "gemini-4-hydrogen"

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

    @field_validator("storage_path", "fonts_dir", mode="before")
    @classmethod
    def resolve_path(cls, v: str | Path) -> Path:
        """Resolve relative paths to absolute paths."""
        if isinstance(v, str):
            v = Path(v)
        return v.resolve()

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        """Parse CORS origins from JSON array, comma-separated string, or list."""
        if isinstance(v, str):
            stripped = v.strip()
            if stripped.startswith("["):
                loaded = json.loads(stripped)
                return [str(origin).strip() for origin in loaded if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return v

    @property
    def gemini_configured(self) -> bool:
        """Check if Gemini API key is configured."""
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    def get_model_for_task(self, task: str) -> str:
        """Get the configured Gemini model for a specific task, falling back to default."""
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


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
