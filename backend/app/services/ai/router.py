"""Centralized AI router handling model resolution, retries, validation, and usage logging."""

import time
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.errors import AppError
from app.db.models.usage import AIUsageLog
from app.services.ai.client import AICompletionResult, GeminiClient
from app.services.ai.model_config import AITask, ModelRegistry
from app.services.ai.response_parser import validate_model_response
from app.services.ai.retry_handler import retry_async

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class ConnectionTestSchema(BaseModel):
    """Expected JSON response for Gemini connectivity smoke check."""

    status: str


class AIRouter:
    """Single orchestration entrypoint for all AI completions across the app."""

    def __init__(
        self,
        *,
        app_settings: Settings | None = None,
        client: GeminiClient | None = None,
        registry: ModelRegistry | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._client = client or GeminiClient(app_settings=self._settings)
        self._registry = registry or ModelRegistry(app_settings=self._settings)

    async def generate_structured(
        self,
        *,
        task: AITask | str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        db: AsyncSession | None = None,
        project_id: str | None = None,
        model_override: str | None = None,
    ) -> tuple[SchemaT, AICompletionResult]:
        """Run a task-configured AI completion, validate JSON output, and log token usage."""
        task_cfg = self._registry.get_task_config(task)
        target_model = model_override or task_cfg.model
        start = time.perf_counter()

        try:
            result = await retry_async(
                lambda: self._client.complete(
                    model=target_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=task_cfg.temperature,
                    max_tokens=task_cfg.max_tokens,
                    expect_json=True,
                    response_schema=response_schema,
                ),
                max_retries=self._settings.gemini_max_retries,
            )
            validated = validate_model_response(result.content, response_schema)
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                project_id=project_id,
                task_type=task_cfg.task.value,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.total_tokens,
                latency_ms=latency_ms,
                success=True,
                error_code=None,
            )
            return validated, result
        except AppError as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                project_id=project_id,
                task_type=task_cfg.task.value,
                model=target_model,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_code=exc.code,
            )
            raise

    async def test_connection(
        self,
        *,
        db: AsyncSession | None = None,
        model_override: str | None = None,
    ) -> AICompletionResult:
        """Perform a lightweight JSON completion to verify Gemini credentials & model."""
        target_model = model_override or self._settings.gemini_default_model
        start = time.perf_counter()
        try:
            result = await self._client.complete(
                model=target_model,
                system_prompt='Respond strictly with valid JSON: {"status": "ok"}',
                user_prompt="Ping",
                temperature=0.0,
                max_tokens=64,
                expect_json=True,
                response_schema=ConnectionTestSchema,
            )
            validate_model_response(result.content, ConnectionTestSchema)
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                project_id=None,
                task_type="connection_test",
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.total_tokens,
                latency_ms=latency_ms,
                success=True,
                error_code=None,
            )
            return result
        except AppError as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                project_id=None,
                task_type="connection_test",
                model=target_model,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_code=exc.code,
            )
            raise

    async def _record_usage(
        self,
        *,
        db: AsyncSession | None,
        project_id: str | None,
        task_type: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        latency_ms: int,
        success: bool,
        error_code: str | None,
    ) -> None:
        if db is None:
            return
        log = AIUsageLog(
            project_id=project_id,
            task_type=task_type,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            success=success,
            error_code=error_code,
        )
        db.add(log)
        await db.commit()
