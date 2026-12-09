"""Task-based AI model registry and configuration resolver."""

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
    provider: str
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
    """Resolves per-task AI model IDs, providers, and generation parameters."""

    def __init__(self, app_settings: Settings | None = None) -> None:
        self._settings = app_settings or settings

    def get_task_config(self, task: AITask | str) -> TaskConfig:
        """Resolve provider, model, temperature, and token limits for a task."""
        resolved_task = task if isinstance(task, AITask) else AITask(task)

        # Resolve provider for this task
        provider = self._settings.get_provider_for_task(resolved_task.value)

        # Resolve model for this task and provider
        model = self._settings.get_model_for_task(resolved_task.value, provider)

        temperature = self._settings.get_temperature_for_task(resolved_task.value)

        # Check if this is an override (task-specific model differs from provider default)
        default_model = (
            self._settings.nemotron_default_model
            if provider == "nemotron"
            else self._settings.gemini_default_model
        )
        is_override = bool(model and model != default_model)

        return TaskConfig(
            task=resolved_task,
            provider=provider,
            model=model,
            temperature=temperature,
            is_override=is_override,
            max_tokens=_DEFAULT_MAX_TOKENS.get(resolved_task, 4096),
        )

    def list_task_configs(self) -> list[TaskConfig]:
        """Return resolved configurations for all registered AI tasks."""
        return [self.get_task_config(task) for task in AITask]

    def get_task_model_map(self) -> dict[str, dict[str, str]]:
        """Return a mapping of task name -> {provider, model}."""
        return {
            cfg.task.value: {"provider": cfg.provider, "model": cfg.model}
            for cfg in self.list_task_configs()
        }
