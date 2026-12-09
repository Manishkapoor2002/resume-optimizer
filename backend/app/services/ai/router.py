"""Centralized AI router handling model resolution, retries, validation, and usage logging."""

import time
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.crypto import decrypt_secret
from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.models.project import ResumeProject
from app.db.models.usage import AIUsageLog
from app.db.models.user import User
from app.services.ai.model_config import AITask, ModelRegistry
from app.services.ai.prompts import UNTRUSTED_DATA_DEFENSE_RULE, wrap_untrusted_data
from app.services.ai.providers import (
    AICompletionResult,
    AIProvider,
    ProviderError,
    ProviderMalformedResponseError,
    get_provider_registry,
)
from app.services.ai.response_parser import validate_model_response
from app.services.ai.retry_handler import retry_async

SchemaT = TypeVar("SchemaT", bound=BaseModel)
logger = get_logger(__name__)


class ConnectionTestSchema(BaseModel):
    """Expected JSON response for connectivity smoke check."""

    status: str


# Provider-agnostic fallback eligible error codes
_FALLBACK_ELIGIBLE_CODES = frozenset(
    {
        "PROVIDER_ERROR",
        "PROVIDER_SERVER_ERROR",
        "PROVIDER_TIMEOUT",
        "PROVIDER_RATE_LIMITED",
        "PROVIDER_MODEL_UNAVAILABLE",
        "PROVIDER_MALFORMED_RESPONSE",
    }
)


class AIRouter:
    """Single orchestration entrypoint for all AI completions across the app."""

    def __init__(
        self,
        *,
        app_settings: Settings | None = None,
        registry: ModelRegistry | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._registry = registry or ModelRegistry(app_settings=self._settings)
        self._provider_registry = get_provider_registry(app_settings=self._settings)

    async def _resolve_provider_for_call(
        self,
        *,
        task: AITask,
        db: AsyncSession | None,
        user_id: str | None,
        project_id: str | None,
    ) -> AIProvider:
        """Resolve provider for task, with per-user API key and provider preference support."""
        task_cfg = self._registry.get_task_config(task)

        # Resolve provider: user preference > task env override > global default
        provider_name = task_cfg.provider
        if db is not None:
            resolved_user_id = user_id
            if resolved_user_id is None and project_id is not None:
                resolved_user_id = (
                    await db.execute(
                        select(ResumeProject.owner_id).where(ResumeProject.id == project_id)
                    )
                ).scalar_one_or_none()
            if resolved_user_id is not None:
                user_provider = (
                    await db.execute(
                        select(User.default_ai_provider).where(User.id == resolved_user_id)
                    )
                ).scalar_one_or_none()
                if user_provider:
                    provider_name = user_provider

        provider = self._provider_registry.get_provider_for_task(provider_name)

        # If no DB or custom client injected, return base provider
        if db is None:
            return provider

        # Try to get per-user API key for the provider
        resolved_user_id = user_id
        if resolved_user_id is None and project_id is not None:
            resolved_user_id = (
                await db.execute(
                    select(ResumeProject.owner_id).where(ResumeProject.id == project_id)
                )
            ).scalar_one_or_none()
        if resolved_user_id is None:
            return provider

        # Get user's encrypted API key for the provider
        encrypted_key = None
        if provider_name == "gemini":
            encrypted_key = (
                await db.execute(
                    select(User.gemini_api_key_encrypted).where(User.id == resolved_user_id)
                )
            ).scalar_one_or_none()
        elif task_cfg.provider == "nemotron":
            encrypted_key = (
                await db.execute(
                    select(User.nemotron_api_key_encrypted).where(User.id == resolved_user_id)
                )
            ).scalar_one_or_none()

        if not encrypted_key:
            return provider

        user_api_key = decrypt_secret(encrypted_key)
        # Create new provider instance with user's key
        if task_cfg.provider == "gemini":
            from app.services.ai.providers import GeminiProvider

            return GeminiProvider(app_settings=self._settings, api_key_override=user_api_key)
        elif task_cfg.provider == "nemotron":
            from app.services.ai.providers import NemotronProvider

            return NemotronProvider(app_settings=self._settings, api_key_override=user_api_key)

        return provider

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
            active_provider = await self._resolve_provider_for_call(
                task=task_cfg.task,
                db=db,
                user_id=user_id,
                project_id=project_id,
            )
            bounded_system_prompt = f"{system_prompt}\n\n{UNTRUSTED_DATA_DEFENSE_RULE}"

            # Determine if provider supports thinking config
            thinking_level = None
            if active_provider.supports_thinking_config():
                thinking_level = self._settings.ai_thinking_level

            async def run_model_once(model_name: str, prompt: str) -> AICompletionResult:
                return await retry_async(
                    lambda: active_provider.complete(
                        model=model_name,
                        system_prompt=bounded_system_prompt,
                        user_prompt=prompt,
                        temperature=task_cfg.temperature,
                        max_tokens=task_cfg.max_tokens,
                        expect_json=True,
                        response_schema=response_schema,
                        thinking_level=thinking_level,
                    ),
                    max_retries=self._get_max_retries(task_cfg.provider),
                )

            async def complete_with_repair(
                model_name: str, prompt: str
            ) -> tuple[SchemaT, AICompletionResult]:
                completion_res = await run_model_once(model_name, prompt)
                try:
                    parsed = validate_model_response(completion_res.content, response_schema)
                    return parsed, completion_res
                except ProviderMalformedResponseError as validation_error:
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
                        "Requesting one repair for malformed structured output",
                        task_type=task_cfg.task.value,
                        provider=task_cfg.provider,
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
                # Try fallback to default provider if different
                fallback_provider_name = (
                    "nemotron" if task_cfg.provider == "gemini" else "gemini"
                )
                fallback_provider = self._provider_registry.get_provider(fallback_provider_name)
                fallback_model = self._settings.get_model_for_task(
                    task_cfg.task.value, fallback_provider_name
                )

                if (
                    fallback_provider
                    and provider_error.code in _FALLBACK_ELIGIBLE_CODES
                    and fallback_model
                    and fallback_model != target_model
                ):
                    logger.warning(
                        "Falling back to alternate provider after primary failure",
                        task_type=task_cfg.task.value,
                        primary_provider=task_cfg.provider,
                        primary_model=target_model,
                        fallback_provider=fallback_provider_name,
                        fallback_model=fallback_model,
                        error_code=provider_error.code,
                    )
                    # Retry with fallback provider
                    active_provider = fallback_provider
                    thinking_level = None
                    if active_provider.supports_thinking_config():
                        thinking_level = self._settings.ai_thinking_level

                    async def run_fallback(model_name: str, prompt: str) -> AICompletionResult:
                        return await retry_async(
                            lambda: active_provider.complete(
                                model=model_name,
                                system_prompt=bounded_system_prompt,
                                user_prompt=prompt,
                                temperature=task_cfg.temperature,
                                max_tokens=task_cfg.max_tokens,
                                expect_json=True,
                                response_schema=response_schema,
                                thinking_level=thinking_level,
                            ),
                            max_retries=self._get_max_retries(fallback_provider_name),
                        )

                    async def complete_fallback_with_repair(
                        model_name: str, prompt: str
                    ) -> tuple[SchemaT, AICompletionResult]:
                        completion_res = await run_fallback(model_name, prompt)
                        try:
                            parsed = validate_model_response(
                                completion_res.content, response_schema
                            )
                            return parsed, completion_res
                        except ProviderMalformedResponseError as validation_error:
                            repair_prompt = (
                                "Your previous response failed JSON parsing or schema validation. "
                                "Return a corrected response as valid JSON matching the required schema. "
                                "Preserve its meaning and do not invent facts.\n"
                                f"Validation error: {validation_error.message}\n\n"
                                f"{wrap_untrusted_data('invalid_model_response', completion_res.content)}"
                            )
                            if len(repair_prompt) > self._settings.max_prompt_chars:
                                raise
                            repair_res = await run_fallback(model_name, repair_prompt)
                            combined_res = AICompletionResult(
                                content=repair_res.content,
                                model=repair_res.model,
                                prompt_tokens=completion_res.prompt_tokens
                                + repair_res.prompt_tokens,
                                completion_tokens=(
                                    completion_res.completion_tokens
                                    + repair_res.completion_tokens
                                ),
                                total_tokens=completion_res.total_tokens
                                + repair_res.total_tokens,
                            )
                            return (
                                validate_model_response(combined_res.content, response_schema),
                                combined_res,
                            )

                    validated, result = await complete_fallback_with_repair(
                        fallback_model, user_prompt
                    )
                else:
                    raise

            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                user_id=user_id,
                project_id=project_id,
                task_type=task_cfg.task.value,
                provider=task_cfg.provider,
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
                provider=task_cfg.provider,
                model=result.model if result is not None else target_model,
                prompt_tokens=result.prompt_tokens if result is not None else 0,
                completion_tokens=result.completion_tokens if result is not None else 0,
                total_tokens=result.total_tokens if result is not None else 0,
                latency_ms=latency_ms,
                success=False,
                error_code=exc.code,
            )
            raise

    def _get_max_retries(self, provider_name: str) -> int:
        """Get max retries for a provider."""
        if provider_name == "nemotron":
            return self._settings.nemotron_max_retries
        return self._settings.gemini_max_retries

    async def test_connection(
        self,
        *,
        db: AsyncSession | None = None,
        user_id: str | None = None,
        provider: str | None = None,
        model_override: str | None = None,
    ) -> AICompletionResult:
        """Perform a lightweight JSON completion to verify provider credentials & model."""
        provider_name = provider or self._settings.ai_default_provider
        active_provider = self._provider_registry.get_provider(provider_name)

        if not active_provider:
            raise AppError(
                code="PROVIDER_NOT_CONFIGURED",
                message=f"Provider '{provider_name}' is not configured",
                status_code=503,
            )

        target_model = model_override or self._settings.get_model_for_task(
            "extraction", provider_name
        )
        start = time.perf_counter()
        try:
            result = await active_provider.test_connection(target_model)
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                user_id=user_id,
                project_id=None,
                task_type="connection_test",
                provider=provider_name,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                total_tokens=result.total_tokens,
                latency_ms=latency_ms,
                success=True,
                error_code=None,
            )
            return result
        except ProviderError as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            await self._record_usage(
                db=db,
                user_id=user_id,
                project_id=None,
                task_type="connection_test",
                provider=provider_name,
                model=target_model,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_code=exc.code,
            )
            raise AppError(
                code=exc.code,
                message=exc.message,
                status_code=exc.status_code,
                retryable=exc.retryable,
                details=exc.details,
            ) from exc

    async def _record_usage(
        self,
        *,
        db: AsyncSession | None,
        user_id: str | None = None,
        project_id: str | None,
        task_type: str,
        provider: str,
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
            model=f"{provider}:{model}",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            success=success,
            error_code=error_code,
        )
        db.add(log)
        await db.commit()