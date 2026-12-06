"""Task-based Gemini model registry and configuration resolver."""

from dataclasses import dataclass
from enum import StrEnum

from app.core.config import Settings, settings


class AITask(StrEnum):
    """Supported AI workflow tasks."""

    EXTRACTION = "extraction"
    ANALYSIS = "analysis"
    SCORING = "scoring"
    FEEDBACK = "feedback"
    JD_MATCHING = "jd_matching"
    REWRITE = "rewrite"
    EVALUATION = "evaluation"


@dataclass(frozen=True)
class TaskConfig:
    """Resolved model and generation parameters for an AI task."""

    task: AITask
    model: str
    temperature: float
    is_override: bool
    max_tokens: int


_DEFAULT_MAX_TOKENS: dict[AITask, int] = {
    AITask.EXTRACTION: 8192,
    AITask.ANALYSIS: 10240,
    AITask.SCORING: 10240,
    AITask.FEEDBACK: 8192,
    AITask.JD_MATCHING: 8192,
    AITask.REWRITE: 12288,
    AITask.EVALUATION: 10240,
}


class ModelRegistry:
    """Resolves per-task Gemini model IDs and generation parameters."""

    def __init__(self, app_settings: Settings | None = None) -> None:
        self._settings = app_settings or settings

    def get_task_config(self, task: AITask | str) -> TaskConfig:
        """Resolve Gemini model, temperature, and token limits for a task."""
        resolved_task = task if isinstance(task, AITask) else AITask(task)
        override_model = self._get_override_model(resolved_task)
        model = override_model or self._settings.gemini_default_model
        temperature = self._settings.get_temperature_for_task(resolved_task.value)
        return TaskConfig(
            task=resolved_task,
            model=model,
            temperature=temperature,
            is_override=bool(override_model and model != self._settings.gemini_default_model),
            max_tokens=_DEFAULT_MAX_TOKENS.get(resolved_task, 4096),
        )

    def _get_override_model(self, task: AITask) -> str:
        mapping = {
            AITask.EXTRACTION: self._settings.gemini_extraction_model,
            AITask.ANALYSIS: self._settings.gemini_analysis_model,
            AITask.SCORING: self._settings.gemini_scoring_model,
            AITask.FEEDBACK: self._settings.gemini_feedback_model,
            AITask.JD_MATCHING: self._settings.gemini_jd_matching_model,
            AITask.REWRITE: self._settings.gemini_rewrite_model,
            AITask.EVALUATION: self._settings.gemini_evaluation_model,
        }
        return mapping[task].strip()

    def list_task_configs(self) -> list[TaskConfig]:
        """Return resolved configurations for all registered AI tasks."""
        return [self.get_task_config(task) for task in AITask]

    def get_task_model_map(self) -> dict[str, str]:
        """Return a mapping of task name -> resolved Gemini model ID."""
        return {cfg.task.value: cfg.model for cfg in self.list_task_configs()}
