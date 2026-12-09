"""NVIDIA Nemotron provider implementation using OpenAI-compatible API."""

from typing import Any, cast

import httpx
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion
from pydantic import BaseModel

from app.core.config import Settings, settings
from app.core.logging import get_logger
from app.services.ai.providers.base import (
    AICompletionResult,
    AIProvider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderMalformedResponseError,
    ProviderModelUnavailableError,
    ProviderRateLimitError,
    ProviderServerError,
    ProviderTimeoutError,
)

logger = get_logger(__name__)


class NemotronProvider(AIProvider):
    """NVIDIA Nemotron API provider using OpenAI-compatible chat completions."""

    def __init__(
        self,
        app_settings: Settings | None = None,
        api_key_override: str | None = None,
        base_url_override: str | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._api_key_override = (api_key_override or "").strip() or None
        self._base_url_override = (base_url_override or "").strip() or None
        self._client: AsyncOpenAI | None = None

    @property
    def provider_name(self) -> str:
        return "nemotron"

    def supports_json_schema(self) -> bool:
        return True

    def supports_thinking_config(self) -> bool:
        return False

    def _get_client(self) -> AsyncOpenAI:
        resolved_key = self._api_key_override or (self._settings.nemotron_api_key or "").strip()
        if not resolved_key and self._client is None:
            raise ProviderAuthError("Nemotron API key not configured")
        if self._client is None:
            base_url = self._base_url_override or self._settings.nemotron_base_url
            timeout = self._settings.nemotron_timeout_seconds
            self._client = AsyncOpenAI(
                api_key=resolved_key,
                base_url=base_url,
                timeout=timeout,
                max_retries=0,  # We handle retries at router level
            )
        return self._client

    def _build_messages(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> list[dict[str, str]]:
        """Build OpenAI-format messages array."""
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def _build_response_format(
        self,
        expect_json: bool,
        response_schema: type[BaseModel] | None,
    ) -> dict[str, Any] | None:
        """Build response_format for OpenAI API."""
        if not expect_json:
            return None
        if response_schema is not None:
            # Use JSON Schema mode
            schema = response_schema.model_json_schema()
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": "structured_output",
                    "strict": True,
                    "schema": schema,
                },
            }
        # Use basic JSON object mode
        return {"type": "json_object"}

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
        thinking_level: str | None = None,  # Not supported by Nemotron
    ) -> AICompletionResult:
        """Send a generation request to Nemotron API."""
        client = self._get_client()
        messages = self._build_messages(system_prompt, user_prompt)
        response_format = self._build_response_format(expect_json, response_schema)

        try:
            completion: ChatCompletion = await client.chat.completions.create(
                model=model,
                messages=cast(Any, messages),
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=cast(Any, response_format),
            )
        except Exception as exc:
            raise _translate_error(exc, model) from exc

        content = _extract_text_content(completion)
        usage = completion.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        total_tokens = usage.total_tokens if usage else prompt_tokens + completion_tokens

        logger.info(
            "Nemotron API response received",
            model=completion.model,
            response_chars=len(content),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
        logger.debug(
            "Nemotron API response preview",
            model=completion.model,
            response_preview=content[:1200],
            response_truncated=len(content) > 1200,
        )

        return AICompletionResult(
            content=content,
            model=completion.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    async def test_connection(self, model: str) -> AICompletionResult:
        """Perform a lightweight connectivity check."""
        client = self._get_client()

        class TestResponse(BaseModel):
            status: str

        completion: ChatCompletion = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": 'Respond strictly with valid JSON: {"status": "ok"}'},
                {"role": "user", "content": "Ping"},
            ],
            temperature=0.0,
            max_tokens=256,
            response_format={"type": "json_object"},
        )

        content = _extract_text_content(completion)
        # Validate it's valid JSON
        TestResponse.model_validate_json(content)

        usage = completion.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        total_tokens = usage.total_tokens if usage else prompt_tokens + completion_tokens

        return AICompletionResult(
            content=content,
            model=completion.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )


def _extract_text_content(completion: ChatCompletion) -> str:
    """Extract text content from OpenAI ChatCompletion."""
    if not completion.choices:
        raise ProviderMalformedResponseError("Nemotron returned no choices")
    choice = completion.choices[0]
    if not choice.message or not choice.message.content:
        raise ProviderMalformedResponseError("Nemotron returned empty content")
    return choice.message.content


def _translate_error(exc: Exception, model: str) -> ProviderError:
    """Translate OpenAI/HTTP exceptions to ProviderError."""
    # OpenAI SDK errors
    if hasattr(exc, "status_code"):
        status_code = getattr(exc, "status_code", 500)
        message = str(getattr(exc, "message", "") or str(exc))
        if status_code in (401, 403):
            return ProviderAuthError()
        if status_code == 429:
            return ProviderRateLimitError(
                message="Nemotron API rate limit exceeded",
                quota_exhausted="quota" in message.lower(),
            )
        if status_code == 404:
            return ProviderModelUnavailableError(model)
        if status_code >= 500:
            return ProviderServerError(
                "Nemotron API returned a server error",
                status_code=status_code,
                detail=message,
            )
        return ProviderError(
            f"Nemotron API request failed: {message}",
            code="PROVIDER_CLIENT_ERROR",
            status_code=502,
            retryable=status_code >= 500,
            details={"provider_status": status_code},
        )

    # httpx/timeout errors
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return ProviderTimeoutError(settings.nemotron_timeout_seconds)
    if isinstance(exc, httpx.HTTPError):
        return ProviderConnectionError("Unable to connect to Nemotron API")

    # Generic error
    logger.exception("Unexpected Nemotron error", model=model, error=str(exc))
    return ProviderError(
        f"Nemotron request failed: {exc}",
        code="PROVIDER_UNEXPECTED_ERROR",
        status_code=502,
        retryable=True,
    )
