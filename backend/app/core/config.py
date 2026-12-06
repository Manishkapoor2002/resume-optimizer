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

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str = "http://localhost:5173"
    openrouter_app_name: str = "Resume Optimizer"
    openrouter_timeout_seconds: int = 60
    openrouter_max_retries: int = 3

    # OpenRouter Models (task-specific with fallback to default)
    openrouter_default_model: str = "openai/gpt-4o-mini"
    openrouter_extraction_model: str = ""
    openrouter_analysis_model: str = ""
    openrouter_scoring_model: str = ""
    openrouter_feedback_model: str = ""
    openrouter_jd_matching_model: str = ""
    openrouter_rewrite_model: str = ""
    openrouter_evaluation_model: str = ""

    # AI Generation Parameters
    ai_temperature_extraction: float = 0.0
    ai_temperature_analysis: float = 0.1
    ai_temperature_scoring: float = 0.0
    ai_temperature_feedback: float = 0.2
    ai_temperature_jd_matching: float = 0.0
    ai_temperature_rewrite: float = 0.3
    ai_temperature_evaluation: float = 0.0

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
    def openrouter_configured(self) -> bool:
        """Check if OpenRouter API key is configured."""
        return bool(self.openrouter_api_key and self.openrouter_api_key.strip())

    def get_model_for_task(self, task: str) -> str:
        """Get the model for a specific task, falling back to default."""
        task_models = {
            "extraction": self.openrouter_extraction_model,
            "analysis": self.openrouter_analysis_model,
            "scoring": self.openrouter_scoring_model,
            "feedback": self.openrouter_feedback_model,
            "jd_matching": self.openrouter_jd_matching_model,
            "rewrite": self.openrouter_rewrite_model,
            "evaluation": self.openrouter_evaluation_model,
        }
        model = task_models.get(task, "")
        return model if model else self.openrouter_default_model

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
