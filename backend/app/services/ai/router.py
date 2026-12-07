"""Centralized AI router handling model resolution, retries, validation, and usage logging."""

import time
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.crypto import decrypt_secret
from app.core.errors import AppError, GeminiMalformedResponseError
from app.core.logging import get_logger
from app.db.models.project import ResumeProject
from app.db.models.usage import AIUsageLog
from app.db.models.user import User
from app.services.ai.client import AICompletionResult, GeminiClient
from app.services.ai.model_config import AITask, ModelRegistry
from app.services.ai.prompts import UNTRUSTED_DATA_DEFENSE_RULE, wrap_untrusted_data
from app.services.ai.response_parser import validate_model_response
from app.services.ai.retry_handler import retry_async

SchemaT = TypeVar("SchemaT", bound=BaseModel)
logger = get_logger(__name__)


class ConnectionTestSchema(BaseModel):
    """Expected JSON response for Gemini connectivity smoke check."""

    status: str


_FALLBACK_ELIGIBLE_CODES = frozenset(
    {
        "GEMINI_PROVIDER_ERROR",
        "GEMINI_TIMEOUT",
        "GEMINI_RATE_LIMITED",
        "GEMINI_MODEL_UNAVAILABLE",
        "GEMINI_MALFORMED_RESPONSE",
    }
)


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
        self._custom_client_injected = client is not None
        self._client = client or GeminiClient(app_settings=self._settings)
        self._registry = registry or ModelRegistry(app_settings=self._settings)

    async def _resolve_client_for_call(
        self,
        *,
        db: AsyncSession | None,
        user_id: str | None,
        project_id: str | None,
    ) -> GeminiClient:
        """Resolve per-user encrypted Gemini key if configured, else fall back cleanly."""
        if self._custom_client_injected or db is None:
            return self._client

        resolved_user_id = user_id
        if resolved_user_id is None and project_id is not None:
            resolved_user_id = (
                await db.execute(
                    select(ResumeProject.owner_id).where(ResumeProject.id == project_id)
                )
            ).scalar_one_or_none()
        if resolved_user_id is None:
            return self._client

        encrypted_key = (
            await db.execute(
                select(User.gemini_api_key_encrypted).where(User.id == resolved_user_id)
            )
        ).scalar_one_or_none()
        if not encrypted_key:
            return self._client

        user_api_key = decrypt_secret(encrypted_key)
        return GeminiClient(app_settings=self._settings, api_key_override=user_api_key)

    async def generate_structured(
        self,
        *,
        task: AITask | str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        db: AsyncSession | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
        model_override: str | None = None,
    ) -> tuple[SchemaT, AICompletionResult]:
        """Run a task-configured AI completion, validate JSON output, and log token usage."""
        if len(user_prompt) > self._settings.max_prompt_chars:
            raise AppError(
                code="PROMPT_TOO_LARGE",
                message="Input document content exceeds maximum allowed AI prompt size.",
                status_code=413,
            )
        task_cfg = self._registry.get_task_config(task)
        target_model = model_override or task_cfg.model
        start = time.perf_counter()
        result: AICompletionResult | None = None

        try:
            active_client = await self._resolve_client_for_call(
                db=db,
                user_id=user_id,
                project_id=project_id,
            )
            bounded_system_prompt = f"{system_prompt}\n\n{UNTRUSTED_DATA_DEFENSE_RULE}"

            async def run_model_once(model_name: str, prompt: str) -> AICompletionResult:
                return await retry_async(
                    lambda: active_client.complete(
                        model=model_name,
                        system_prompt=bounded_system_prompt,
                        user_prompt=prompt,
                        temperature=task_cfg.temperature,
                        max_tokens=task_cfg.max_tokens,
                        expect_json=True,
                        response_schema=response_schema,
                    ),
                    max_retries=self._settings.gemini_max_retries,
                )

            async def complete_with_repair(
                model_name: str, prompt: str
            ) -> tuple[SchemaT, AICompletionResult]:
                completion_res = await run_model_once(model_name, prompt)
                try:
                    parsed = validate_model_response(completion_res.content, response_schema)
                    return parsed, completion_res
                except GeminiMalformedResponseError as validation_error:
                    repair_prompt = (
                        "Your previous response failed JSON parsing or schema validation. "
                        "Return a corrected response as valid JSON matching the required schema. "
                        "Preserve its meaning and do not invent facts.\n"
                        f"Validation error: {validation_error.message}\n\n"
                        f"{wrap_untrusted_data('invalid_model_response', completion_res.content)}"
                    )
                    if len(repair_prompt) > self._settings.max_prompt_chars:
                        raise
                    logger.warning(
                        "Requesting one repair for malformed Gemini structured output",
                        task_type=task_cfg.task.value,
                        model=completion_res.model,
                        error_code=validation_error.code,
                    )
                    repair_res = await run_model_once(model_name, repair_prompt)
                    combined_res = AICompletionResult(
                        content=repair_res.content,
                        model=repair_res.model,
                        prompt_tokens=completion_res.prompt_tokens + repair_res.prompt_tokens,
                        completion_tokens=(
                            completion_res.completion_tokens + repair_res.completion_tokens
                        ),
                        total_tokens=completion_res.total_tokens + repair_res.total_tokens,
                    )
                    return (
                        validate_model_response(combined_res.content, response_schema),
                        combined_res,
                    )

            try:
                validated, result = await complete_with_repair(target_model, user_prompt)
            except AppError as provider_error:
                fallback_model = self._settings.gemini_default_model.strip()
                if (
                    provider_error.code not in _FALLBACK_ELIGIBLE_CODES
                    or not fallback_model
                    or fallback_model == target_model
                ):
                    raise
                logger.warning(
                    "Falling back to default Gemini model after primary failure",
                    task_type=task_cfg.task.value,
                    primary_model=target_model,
                    fallback_model=fallback_model,
                    error_code=provider_error.code,
                )
                validated, result = await complete_with_repair(fallback_model, user_prompt)

            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                user_id=user_id,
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
                user_id=user_id,
                project_id=project_id,
                task_type=task_cfg.task.value,
                model=result.model if result is not None else target_model,
                prompt_tokens=result.prompt_tokens if result is not None else 0,
                completion_tokens=result.completion_tokens if result is not None else 0,
                total_tokens=result.total_tokens if result is not None else 0,
                latency_ms=latency_ms,
                success=False,
                error_code=exc.code,
            )
            raise

    async def test_connection(
        self,
        *,
        db: AsyncSession | None = None,
        user_id: str | None = None,
        model_override: str | None = None,
    ) -> AICompletionResult:
        """Perform a lightweight JSON completion to verify Gemini credentials & model."""
        target_model = model_override or self._settings.gemini_default_model
        start = time.perf_counter()
        try:
            active_client = await self._resolve_client_for_call(
                db=db,
                user_id=user_id,
                project_id=None,
            )
            result = await active_client.complete(
                model=target_model,
                system_prompt='Respond strictly with valid JSON: {"status": "ok"}',
                user_prompt="Ping",
                temperature=0.0,
                max_tokens=256,
                expect_json=True,
                response_schema=ConnectionTestSchema,
            )
            validate_model_response(result.content, ConnectionTestSchema)
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                user_id=user_id,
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
                user_id=user_id,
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
        user_id: str | None = None,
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
        resolved_user_id = user_id
        if resolved_user_id is None and project_id is not None:
            resolved_user_id = (
                await db.execute(
                    select(ResumeProject.owner_id).where(ResumeProject.id == project_id)
                )
            ).scalar_one_or_none()
        log = AIUsageLog(
            user_id=resolved_user_id,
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
