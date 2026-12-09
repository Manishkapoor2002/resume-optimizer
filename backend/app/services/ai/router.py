"""Centralized AI router handling model resolution, retries, validation, and usage logging."""

import time
from typing import Any, TypeVar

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
        "GEMINI_API_ERROR",
        "GEMINI_PROVIDER_ERROR",
        "GEMINI_TIMEOUT",
        "GEMINI_RATE_LIMITED",
        "GEMINI_MODEL_UNAVAILABLE",
        "GEMINI_MALFORMED_RESPONSE",
    }
)


class _InjectedClientProvider(AIProvider):
    """Adapter allowing legacy injected GeminiClient instances in AIRouter."""

    def __init__(self, client: Any) -> None:
        self._client = client

    @property
    def provider_name(self) -> str:
        return "gemini"

    def supports_json_schema(self) -> bool:
        return True

    def supports_thinking_config(self) -> bool:
        return True

    async def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 8192,
        expect_json: bool = True,
        response_schema: type[BaseModel] | None = None,
        thinking_level: str | None = None,
    ) -> AICompletionResult:
        res = await self._client.complete(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            expect_json=expect_json,
            response_schema=response_schema,
            thinking_level=thinking_level,
        )
        return AICompletionResult(
            content=res.content,
            model=res.model,
            prompt_tokens=res.prompt_tokens,
            completion_tokens=res.completion_tokens,
            total_tokens=res.total_tokens,
        )

    async def test_connection(self, model: str) -> AICompletionResult:
        return await self.complete(
            model=model,
            system_prompt='Return JSON: {"status": "ok"}',
            user_prompt="ping",
            temperature=0.0,
            max_tokens=64,
            expect_json=True,
            response_schema=ConnectionTestSchema,
        )


class AIRouter:
    """Single orchestration entrypoint for all AI completions across the app."""

    def __init__(
        self,
        *,
        app_settings: Settings | None = None,
        registry: ModelRegistry | None = None,
        client: Any | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._registry = registry or ModelRegistry(app_settings=self._settings)
        self._provider_registry = get_provider_registry(app_settings=self._settings)
        self._injected_provider = _InjectedClientProvider(client) if client is not None else None

    async def _resolve_user_id_for_call(
        self,
        *,
        db: AsyncSession | None,
        user_id: str | None,
        project_id: str | None,
    ) -> str | None:
        if user_id is not None or db is None or project_id is None:
            return user_id
        return (
            await db.execute(
                select(ResumeProject.owner_id).where(ResumeProject.id == project_id)
            )
        ).scalar_one_or_none()

    async def _build_user_provider(
        self,
        provider_name: str,
        *,
        db: AsyncSession | None,
        user_id: str | None,
    ) -> AIProvider | None:
        if db is None or user_id is None:
            return None
        key_col = (
            User.nemotron_api_key_encrypted
            if provider_name == "nemotron"
            else User.gemini_api_key_encrypted
        )
        encrypted_key = (
            await db.execute(select(key_col).where(User.id == user_id))
        ).scalar_one_or_none()
        if not encrypted_key:
            return None
        user_api_key = decrypt_secret(encrypted_key)
        if provider_name == "nemotron":
            from app.services.ai.providers import NemotronProvider

            return NemotronProvider(app_settings=self._settings, api_key_override=user_api_key)
        from app.services.ai.providers import GeminiProvider

        return GeminiProvider(app_settings=self._settings, api_key_override=user_api_key)

    async def _resolve_provider_for_call(
        self,
        *,
        task: AITask,
        db: AsyncSession | None,
        user_id: str | None,
        project_id: str | None,
    ) -> AIProvider:
        """Resolve provider for task, with per-user API key and provider preference support."""
        if self._injected_provider is not None:
            return self._injected_provider
        task_cfg = self._registry.get_task_config(task)
        provider_name = task_cfg.provider
        resolved_user_id = await self._resolve_user_id_for_call(
            db=db, user_id=user_id, project_id=project_id
        )

        if db is not None and resolved_user_id is not None:
            user_provider = (
                await db.execute(
                    select(User.default_ai_provider).where(User.id == resolved_user_id)
                )
            ).scalar_one_or_none()
            if user_provider:
                provider_name = user_provider

        user_override = await self._build_user_provider(
            provider_name, db=db, user_id=resolved_user_id
        )
        if user_override is not None:
            return user_override
        return self._provider_registry.get_provider_for_task(provider_name)

    async def _resolve_client_for_call(
        self,
        *,
        db: AsyncSession | None,
        user_id: str | None,
        project_id: str | None,
    ) -> AIProvider:
        """Backward-compatible alias for _resolve_provider_for_call."""
        return await self._resolve_provider_for_call(
            task=AITask.EXTRACTION,
            db=db,
            user_id=user_id,
            project_id=project_id,
        )

    async def _execute_provider_with_repair(
        self,
        *,
        provider: AIProvider,
        provider_name: str,
        model_name: str,
        task_name: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        response_schema: type[SchemaT],
    ) -> tuple[SchemaT, AICompletionResult]:
        thinking_level = (
            self._settings.ai_thinking_level if provider.supports_thinking_config() else None
        )
        retries = self._get_max_retries(provider_name)

        async def run_once(prompt: str) -> AICompletionResult:
            return await retry_async(
                lambda: provider.complete(
                    model=model_name,
                    system_prompt=system_prompt,
                    user_prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    expect_json=True,
                    response_schema=response_schema,
                    thinking_level=thinking_level,
                ),
                max_retries=retries,
            )

        completion_res = await run_once(user_prompt)
        try:
            return validate_model_response(completion_res.content, response_schema), completion_res
        except (ProviderMalformedResponseError, GeminiMalformedResponseError) as validation_error:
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
                task_type=task_name,
                provider=provider_name,
                model=completion_res.model,
                error_code=validation_error.code,
            )
            repair_res = await run_once(repair_prompt)
            combined_res = AICompletionResult(
                content=repair_res.content,
                model=repair_res.model,
                prompt_tokens=completion_res.prompt_tokens + repair_res.prompt_tokens,
                completion_tokens=completion_res.completion_tokens + repair_res.completion_tokens,
                total_tokens=completion_res.total_tokens + repair_res.total_tokens,
            )
            return validate_model_response(combined_res.content, response_schema), combined_res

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

            try:
                validated, result = await self._execute_provider_with_repair(
                    provider=active_provider,
                    provider_name=active_provider.provider_name,
                    model_name=target_model,
                    task_name=task_cfg.task.value,
                    system_prompt=bounded_system_prompt,
                    user_prompt=user_prompt,
                    temperature=task_cfg.temperature,
                    max_tokens=task_cfg.max_tokens,
                    response_schema=response_schema,
                )
            except AppError as provider_error:
                if self._injected_provider is not None:
                    fallback_name = "gemini"
                    fallback_provider: AIProvider | None = self._injected_provider
                    fallback_model = self._settings.gemini_default_model
                else:
                    fallback_name = (
                        "nemotron" if active_provider.provider_name == "gemini" else "gemini"
                    )
                    fallback_provider = self._provider_registry.get_provider(fallback_name)
                    fallback_model = self._settings.get_model_for_task(
                        task_cfg.task.value, fallback_name
                    )
                can_fallback = (
                    fallback_provider is not None
                    and provider_error.code in _FALLBACK_ELIGIBLE_CODES
                    and bool(fallback_model)
                    and fallback_model != target_model
                )
                if not can_fallback or fallback_provider is None:
                    raise
                logger.warning(
                    "Falling back to alternate provider after primary failure",
                    task_type=task_cfg.task.value,
                    primary_provider=active_provider.provider_name,
                    primary_model=target_model,
                    fallback_provider=fallback_name,
                    fallback_model=fallback_model,
                    error_code=provider_error.code,
                )
                validated, result = await self._execute_provider_with_repair(
                    provider=fallback_provider,
                    provider_name=fallback_name,
                    model_name=fallback_model,
                    task_name=task_cfg.task.value,
                    system_prompt=bounded_system_prompt,
                    user_prompt=user_prompt,
                    temperature=task_cfg.temperature,
                    max_tokens=task_cfg.max_tokens,
                    response_schema=response_schema,
                )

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
        if self._injected_provider is not None:
            active_provider: AIProvider | None = self._injected_provider
        else:
            active_provider = await self._build_user_provider(
                provider_name, db=db, user_id=user_id
            ) or self._provider_registry.get_provider(provider_name)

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
