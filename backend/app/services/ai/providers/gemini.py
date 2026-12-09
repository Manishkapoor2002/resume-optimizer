"""Google Gemini provider implementation."""

import re
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

from app.core.config import Settings, settings
from app.core.logging import get_logger
from app.core.security import mask_contact_pii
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

_RESPONSE_PREVIEW_LIMIT = 1200
_DAILY_QUOTA_PATTERNS = re.compile(
    r"(per\s*day|perday|limit:\s*0|retry\s+in\s+\d+h)",
    re.IGNORECASE,
)


class GeminiProvider(AIProvider):
    """Google Gemini API provider using the v1beta generateContent API."""

    def __init__(
        self,
        app_settings: Settings | None = None,
        sdk_client: genai.Client | None = None,
        api_key_override: str | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._sdk_client = sdk_client
        cleaned_override = (api_key_override or "").strip()
        self._api_key_override = cleaned_override or None

    @property
    def provider_name(self) -> str:
        return "gemini"

    def supports_json_schema(self) -> bool:
        return True

    def supports_thinking_config(self) -> bool:
        return True

    def _get_client(self) -> genai.Client:
        resolved_key = self._api_key_override or (self._settings.gemini_api_key or "").strip()
        if not resolved_key and self._sdk_client is None:
            raise ProviderAuthError("Gemini API key not configured")
        if self._sdk_client is None:
            timeout_ms = max(int(self._settings.gemini_timeout_seconds * 1000), 1000)
            self._sdk_client = genai.Client(
                api_key=resolved_key,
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
        max_tokens: int = 8192,
        expect_json: bool = True,
        response_schema: type[BaseModel] | None = None,
        thinking_level: str | None = None,
    ) -> AICompletionResult:
        """Send a generation request to /v1beta/models/{model}:generateContent."""
        client = self._get_client()
        resolved_thinking = (
            thinking_level if thinking_level is not None else self._settings.ai_thinking_level
        )
        config = self._build_config(
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            expect_json=expect_json,
            response_schema=response_schema,
            thinking_level=resolved_thinking,
        )

        active_schema: type[BaseModel] | None = response_schema
        active_thinking: str | None = resolved_thinking
        try:
            response = await self._call_sdk(client, model, user_prompt, config)
        except ProviderModelUnavailableError as exc:
            msg_lower = exc.message.lower()
            retried = False
            if active_thinking is not None and "thinking" in msg_lower:
                logger.info(
                    "Model rejected thinking_config; retrying without thinking_level",
                    model=model,
                )
                active_thinking = None
                retried = True
            elif expect_json and active_schema is not None and "schema" in msg_lower:
                logger.info(
                    "Model rejected strict response_schema; retrying with response_mime_type JSON",
                    model=model,
                )
                active_schema = None
                retried = True
            if not retried:
                raise
            fallback_cfg = self._build_config(
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                expect_json=expect_json,
                response_schema=active_schema,
                thinking_level=active_thinking,
            )
            response = await self._call_sdk(client, model, user_prompt, fallback_cfg)

        content = _extract_text_content(response)
        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        total_tokens = int(
            getattr(usage, "total_token_count", prompt_tokens + completion_tokens) or 0
        )
        logger.info(
            "Gemini API response received",
            model=str(getattr(response, "model_version", None) or model),
            response_chars=len(content),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
        logger.debug(
            "Gemini API response preview",
            model=str(getattr(response, "model_version", None) or model),
            response_preview=mask_contact_pii(content)[:_RESPONSE_PREVIEW_LIMIT],
            response_truncated=len(content) > _RESPONSE_PREVIEW_LIMIT,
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
        thinking_level: str | None = None,
    ) -> genai_types.GenerateContentConfig:
        kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
            "max_output_tokens": max_tokens,
            "automatic_function_calling": genai_types.AutomaticFunctionCallingConfig(disable=True),
        }
        if thinking_level:
            kwargs["thinking_config"] = genai_types.ThinkingConfig(
                thinking_level=thinking_level,  # type: ignore[arg-type]
            )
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
        """Execute async Gemini v1beta generate_content call and map SDK/transport errors."""
        try:
            return await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except genai_errors.ClientError as exc:
            raise _translate_client_error(exc, model) from exc
        except genai_errors.ServerError as exc:
            status_code = int(getattr(exc, "code", 503) or 503)
            detail = _sanitize_provider_detail(str(getattr(exc, "message", "") or str(exc)))
            if status_code == 504:
                raise ProviderTimeoutError(self._settings.gemini_timeout_seconds) from exc
            raise ProviderServerError(
                "Gemini API returned a transient server error.",
                status_code=status_code,
                detail=detail,
            ) from exc
        except genai_errors.APIError as exc:
            raise ProviderServerError(
                "Gemini API request failed unexpectedly.",
                status_code=502,
                detail=str(getattr(exc, "code", None)),
            ) from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ProviderTimeoutError(self._settings.gemini_timeout_seconds) from exc
        except httpx.HTTPError as exc:
            raise ProviderConnectionError("Unable to connect to Google Gemini API.") from exc

    async def test_connection(self, model: str) -> AICompletionResult:
        """Perform a lightweight JSON completion to verify credentials & model."""
        client = self._get_client()
        from app.services.ai.router import ConnectionTestSchema

        response = await client.aio.models.generate_content(
            model=model,
            contents="Ping",
            config=genai_types.GenerateContentConfig(
                system_instruction='Respond strictly with valid JSON: {"status": "ok"}',
                temperature=0.0,
                max_output_tokens=256,
                response_mime_type="application/json",
                response_schema=ConnectionTestSchema,
            ),
        )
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


def _sanitize_provider_detail(text: str) -> str:
    cleaned = re.sub(r"AIza[0-9A-Za-z_-]{16,}", "[REDACTED]", text)
    return cleaned.strip()[:240]


def _extract_text_content(response: Any) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, BaseModel):
        return parsed.model_dump_json()
    candidates = getattr(response, "candidates", None)
    candidate_list = candidates if isinstance(candidates, list) else []
    prompt_feedback = getattr(response, "prompt_feedback", None)
    logger.warning(
        "Gemini response contained no extractable text",
        model=getattr(response, "model_version", None),
        candidate_count=len(candidate_list),
        finish_reasons=[
            str(getattr(candidate, "finish_reason", None)) for candidate in candidate_list
        ],
        block_reason=str(getattr(prompt_feedback, "block_reason", None)),
    )
    raise ProviderMalformedResponseError("Gemini returned an empty completion payload.")


def _translate_client_error(exc: genai_errors.ClientError, model: str) -> ProviderError:
    status_code = int(getattr(exc, "code", 400) or 400)
    detail = _sanitize_provider_detail(str(getattr(exc, "message", "") or str(exc)))
    if status_code in (401, 403):
        return ProviderAuthError()
    if status_code == 429:
        is_daily_exhausted = bool(_DAILY_QUOTA_PATTERNS.search(detail))
        msg = (
            f"Daily quota exhausted for model '{model}'."
            if is_daily_exhausted
            else "Gemini API rate limit or quota exceeded. Please retry shortly."
        )
        return ProviderRateLimitError(message=msg, quota_exhausted=is_daily_exhausted)
    if status_code == 404:
        return ProviderModelUnavailableError(model)
    if status_code == 400:
        return ProviderModelUnavailableError(model, f"Provider rejected request: {detail}")
    return ProviderError(
        "Gemini API rejected the request.",
        code="PROVIDER_CLIENT_ERROR",
        status_code=502,
        retryable=status_code >= 500,
        details={"provider_status": status_code},
    )
