"""Centralized async Google Gemini client built on the official google-genai SDK."""

from dataclasses import dataclass
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

from app.core.config import Settings, settings
from app.core.errors import (
    GeminiAuthError,
    GeminiError,
    GeminiMalformedResponseError,
    GeminiModelUnavailableError,
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class AICompletionResult:
    """Normalized completion payload and token telemetry from Gemini."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class GeminiClient:
    """Single centralized async client for all Google Gemini API requests."""

    def __init__(
        self,
        app_settings: Settings | None = None,
        sdk_client: genai.Client | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._sdk_client = sdk_client

    def _get_client(self) -> genai.Client:
        if not self._settings.gemini_configured and self._sdk_client is None:
            raise GeminiNotConfiguredError()
        if self._sdk_client is None:
            timeout_ms = max(int(self._settings.gemini_timeout_seconds * 1000), 1000)
            self._sdk_client = genai.Client(
                api_key=self._settings.gemini_api_key,
                http_options=genai_types.HttpOptions(timeout=timeout_ms),
            )
        return self._sdk_client

    async def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        expect_json: bool = True,
        response_schema: type[BaseModel] | None = None,
    ) -> AICompletionResult:
        """Send a generation request to Gemini with structured schema and error mapping."""
        client = self._get_client()
        config = self._build_config(
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            expect_json=expect_json,
            response_schema=response_schema,
        )

        try:
            response = await self._call_sdk(client, model, user_prompt, config)
        except GeminiModelUnavailableError as exc:
            if expect_json and response_schema is not None and "schema" in exc.message.lower():
                logger.info(
                    "Model rejected strict response_schema; retrying with response_mime_type JSON",
                    model=model,
                )
                fallback_cfg = self._build_config(
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    expect_json=True,
                    response_schema=None,
                )
                response = await self._call_sdk(client, model, user_prompt, fallback_cfg)
            else:
                raise

        content = _extract_text_content(response)
        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        total_tokens = int(
            getattr(usage, "total_token_count", prompt_tokens + completion_tokens) or 0
        )

        return AICompletionResult(
            content=content,
            model=str(getattr(response, "model_version", None) or model),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    @staticmethod
    def _build_config(
        *,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        expect_json: bool,
        response_schema: type[BaseModel] | None,
    ) -> genai_types.GenerateContentConfig:
        kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if expect_json:
            kwargs["response_mime_type"] = "application/json"
            if response_schema is not None:
                kwargs["response_schema"] = response_schema
        return genai_types.GenerateContentConfig(**kwargs)

    async def _call_sdk(
        self,
        client: genai.Client,
        model: str,
        contents: str,
        config: genai_types.GenerateContentConfig,
    ) -> Any:
        """Execute async Gemini generate_content call and map SDK/transport exceptions."""
        try:
            return await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except genai_errors.ClientError as exc:
            raise _translate_client_error(exc, model) from exc
        except genai_errors.ServerError as exc:
            status_code = getattr(exc, "code", 503) or 503
            if status_code == 504:
                raise GeminiTimeoutError(self._settings.gemini_timeout_seconds) from exc
            raise GeminiError(
                code="GEMINI_PROVIDER_ERROR",
                message="Gemini API returned a transient server error.",
                status_code=503,
                retryable=True,
                details={"provider_status": status_code},
            ) from exc
        except genai_errors.APIError as exc:
            raise GeminiError(
                code="GEMINI_API_ERROR",
                message="Gemini API request failed unexpectedly.",
                status_code=502,
                retryable=True,
                details={"provider_status": getattr(exc, "code", None)},
            ) from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise GeminiTimeoutError(self._settings.gemini_timeout_seconds) from exc
        except httpx.HTTPError as exc:
            raise GeminiError(
                code="GEMINI_CONNECTION_ERROR",
                message="Unable to connect to Google Gemini API.",
                retryable=True,
            ) from exc


def _extract_text_content(response: Any) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, BaseModel):
        return parsed.model_dump_json()
    raise GeminiMalformedResponseError("Gemini returned an empty completion payload.")


def _translate_client_error(exc: genai_errors.ClientError, model: str) -> GeminiError:
    status_code = int(getattr(exc, "code", 400) or 400)
    detail = str(getattr(exc, "message", "") or str(exc))
    if status_code in (401, 403):
        return GeminiAuthError()
    if status_code == 429:
        return GeminiRateLimitError()
    if status_code == 404:
        return GeminiModelUnavailableError(model)
    if status_code == 400:
        return GeminiModelUnavailableError(model, f"Provider rejected request: {detail}")
    return GeminiError(
        code="GEMINI_CLIENT_ERROR",
        message="Gemini API rejected the request.",
        status_code=502,
        retryable=status_code >= 500,
        details={"provider_status": status_code},
    )
