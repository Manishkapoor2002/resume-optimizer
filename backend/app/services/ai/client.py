"""Centralized async Google Gemini client built on the v1beta Interactions API."""

from dataclasses import dataclass
from typing import Any

import httpx
from google import genai
from google.genai import _interactions_errors as interactions_errors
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
                http_options=genai_types.HttpOptions(
                    api_version="v1beta",
                    timeout=timeout_ms,
                ),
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
        """Send a generation request to /v1beta/interactions with schema and error mapping."""
        client = self._get_client()
        payload = self._build_interaction_kwargs(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            expect_json=expect_json,
            response_schema=response_schema,
        )

        try:
            response = await self._call_sdk(client, payload, model)
        except GeminiModelUnavailableError as exc:
            msg_lower = exc.message.lower()
            if (
                expect_json
                and response_schema is not None
                and any(tok in msg_lower for tok in ("schema", "response_format", "format"))
            ):
                logger.info(
                    "Model rejected strict response_format schema; retrying with JSON MIME type",
                    model=model,
                )
                fallback_payload = self._build_interaction_kwargs(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    expect_json=True,
                    response_schema=None,
                )
                response = await self._call_sdk(client, fallback_payload, model)
            else:
                raise

        content = _extract_text_content(response)
        prompt_tokens, completion_tokens, total_tokens = _extract_usage(response)

        resolved_model = (
            getattr(response, "model", None) or getattr(response, "model_version", None) or model
        )
        return AICompletionResult(
            content=content,
            model=str(resolved_model),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    def _build_interaction_kwargs(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        expect_json: bool,
        response_schema: type[BaseModel] | None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "api_version": "v1beta",
            "model": model,
            "input": user_prompt,
            "system_instruction": system_prompt,
            "generation_config": {
                "temperature": temperature,
                "max_output_tokens": max_tokens,
            },
            "timeout": float(self._settings.gemini_timeout_seconds),
        }
        if expect_json:
            kwargs["response_mime_type"] = "application/json"
            if response_schema is not None:
                kwargs["response_format"] = response_schema.model_json_schema()
        return kwargs

    async def _call_sdk(
        self,
        client: genai.Client,
        interaction_kwargs: dict[str, Any],
        model: str,
    ) -> Any:
        """Execute async Gemini /v1beta/interactions.create and map SDK/transport exceptions."""
        try:
            return await client.aio.interactions.create(**interaction_kwargs)
        except interactions_errors.APITimeoutError as exc:
            raise GeminiTimeoutError(self._settings.gemini_timeout_seconds) from exc
        except interactions_errors.APIConnectionError as exc:
            raise GeminiError(
                code="GEMINI_CONNECTION_ERROR",
                message="Unable to connect to Google Gemini API.",
                retryable=True,
            ) from exc
        except interactions_errors.APIStatusError as exc:
            raise _translate_status_error(
                status_code=int(getattr(exc, "status_code", 502) or 502),
                detail=str(exc),
                model=model,
                timeout_seconds=self._settings.gemini_timeout_seconds,
            ) from exc
        except genai_errors.ClientError as exc:
            raise _translate_status_error(
                status_code=int(getattr(exc, "code", 400) or 400),
                detail=str(getattr(exc, "message", "") or str(exc)),
                model=model,
                timeout_seconds=self._settings.gemini_timeout_seconds,
            ) from exc
        except genai_errors.ServerError as exc:
            status_code = int(getattr(exc, "code", 503) or 503)
            raise _translate_status_error(
                status_code=status_code,
                detail=str(exc),
                model=model,
                timeout_seconds=self._settings.gemini_timeout_seconds,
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


def _extract_usage(response: Any) -> tuple[int, int, int]:
    usage = getattr(response, "usage", None)
    if usage is not None:
        prompt_tokens = int(getattr(usage, "total_input_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "total_output_tokens", 0) or 0)
        total_tokens = int(
            getattr(usage, "total_tokens", prompt_tokens + completion_tokens) or 0
        )
        return prompt_tokens, completion_tokens, total_tokens

    legacy_usage = getattr(response, "usage_metadata", None)
    prompt_tokens = int(getattr(legacy_usage, "prompt_token_count", 0) or 0)
    completion_tokens = int(getattr(legacy_usage, "candidates_token_count", 0) or 0)
    total_tokens = int(
        getattr(legacy_usage, "total_token_count", prompt_tokens + completion_tokens) or 0
    )
    return prompt_tokens, completion_tokens, total_tokens


def _extract_step_text(response: Any) -> str:
    parts: list[str] = []
    for step in getattr(response, "steps", None) or ():
        if getattr(step, "type", None) != "model_output":
            continue
        for item in getattr(step, "content", None) or ():
            if getattr(item, "type", None) == "text":
                text = getattr(item, "text", None)
                if isinstance(text, str):
                    parts.append(text)
    if parts:
        return "".join(parts)

    out_parts: list[str] = []
    for item in getattr(response, "outputs", None) or ():
        if getattr(item, "type", None) == "text":
            text = getattr(item, "text", None)
            if isinstance(text, str):
                out_parts.append(text)
    return "".join(out_parts)


def _extract_text_content(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    step_text = _extract_step_text(response)
    if step_text.strip():
        return step_text

    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, BaseModel):
        return parsed.model_dump_json()

    status_val = getattr(response, "status", None)
    if status_val in ("failed", "cancelled", "budget_exceeded"):
        raise GeminiError(
            code="GEMINI_API_ERROR",
            message=f"Gemini interaction did not complete (status: {status_val}).",
            status_code=502,
            retryable=status_val == "failed",
        )
    raise GeminiMalformedResponseError("Gemini returned an empty completion payload.")


def _translate_status_error(
    *,
    status_code: int,
    detail: str,
    model: str,
    timeout_seconds: int,
) -> GeminiError:
    if status_code in (401, 403):
        return GeminiAuthError()
    if status_code == 429:
        return GeminiRateLimitError()
    if status_code == 404:
        return GeminiModelUnavailableError(model)
    if status_code in (400, 422):
        return GeminiModelUnavailableError(model, f"Provider rejected request: {detail}")
    if status_code == 504:
        return GeminiTimeoutError(timeout_seconds)
    if status_code >= 500:
        return GeminiError(
            code="GEMINI_PROVIDER_ERROR",
            message="Gemini API returned a transient server error.",
            status_code=503,
            retryable=True,
            details={"provider_status": status_code},
        )
    return GeminiError(
        code="GEMINI_CLIENT_ERROR",
        message="Gemini API rejected the request.",
        status_code=502,
        retryable=False,
        details={"provider_status": status_code},
    )
