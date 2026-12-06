"""Centralized async OpenRouter client built on the OpenAI-compatible SDK."""

from dataclasses import dataclass
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import Settings, settings
from app.core.errors import (
    OpenRouterAuthError,
    OpenRouterError,
    OpenRouterMalformedResponseError,
    OpenRouterModelUnavailableError,
    OpenRouterNotConfiguredError,
    OpenRouterRateLimitError,
    OpenRouterTimeoutError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class AICompletionResult:
    """Normalized completion payload and token telemetry from OpenRouter."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class OpenRouterClient:
    """Single centralized async client for all OpenRouter requests."""

    def __init__(
        self,
        app_settings: Settings | None = None,
        sdk_client: AsyncOpenAI | None = None,
    ) -> None:
        self._settings = app_settings or settings
        self._sdk_client = sdk_client

    def _get_client(self) -> AsyncOpenAI:
        if not self._settings.openrouter_configured and self._sdk_client is None:
            raise OpenRouterNotConfiguredError()
        if self._sdk_client is None:
            self._sdk_client = AsyncOpenAI(
                base_url=self._settings.openrouter_base_url,
                api_key=self._settings.openrouter_api_key,
                timeout=float(self._settings.openrouter_timeout_seconds),
                max_retries=0,  # Managed centrally by retry_handler.py
                default_headers={
                    "HTTP-Referer": self._settings.openrouter_site_url,
                    "X-Title": self._settings.openrouter_app_name,
                },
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
    ) -> AICompletionResult:
        """Send a chat completion request to OpenRouter with fallback and error mapping."""
        client = self._get_client()
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if expect_json:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = await self._call_sdk(client, kwargs, model)
        except BadRequestError as exc:
            err_text = str(exc).lower()
            if expect_json and ("response_format" in err_text or "json_object" in err_text):
                logger.info(
                    "Model rejected response_format=json_object; "
                    "retrying with prompt-enforced JSON",
                    model=model,
                )
                kwargs.pop("response_format", None)
                response = await self._call_sdk(client, kwargs, model)
            else:
                raise OpenRouterModelUnavailableError(
                    model, "Provider rejected request parameters."
                ) from exc

        choices = getattr(response, "choices", None) or []
        if not choices or not getattr(choices[0], "message", None):
            raise OpenRouterMalformedResponseError("OpenRouter returned no completion choices.")

        content = choices[0].message.content or ""
        usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", prompt_tokens + completion_tokens) or 0)

        return AICompletionResult(
            content=content,
            model=getattr(response, "model", None) or model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    async def _call_sdk(
        self,
        client: AsyncOpenAI,
        kwargs: dict[str, Any],
        model: str,
    ) -> Any:
        """Execute SDK call and translate provider exceptions to AppErrors."""
        try:
            return await client.chat.completions.create(**kwargs)
        except (AuthenticationError, PermissionDeniedError) as exc:
            raise OpenRouterAuthError() from exc
        except RateLimitError as exc:
            raise OpenRouterRateLimitError() from exc
        except NotFoundError as exc:
            raise OpenRouterModelUnavailableError(model) from exc
        except APITimeoutError as exc:
            raise OpenRouterTimeoutError(self._settings.openrouter_timeout_seconds) from exc
        except APIConnectionError as exc:
            raise OpenRouterError(
                code="OPENROUTER_CONNECTION_ERROR",
                message="Unable to connect to OpenRouter.",
                retryable=True,
            ) from exc
        except BadRequestError:
            raise
        except APIStatusError as exc:
            raise self._translate_status_error(exc, model) from exc

    @staticmethod
    def _translate_status_error(exc: APIStatusError, model: str) -> OpenRouterError:
        """Map OpenAI SDK APIStatusError to standardized OpenRouterError."""
        status_code = getattr(exc, "status_code", 502)
        if status_code in (401, 403):
            return OpenRouterAuthError()
        if status_code == 404:
            return OpenRouterModelUnavailableError(model)
        if status_code == 429:
            return OpenRouterRateLimitError()
        return OpenRouterError(
            code="OPENROUTER_PROVIDER_ERROR",
            message=f"OpenRouter provider returned status {status_code}.",
            status_code=502,
            retryable=status_code >= 500,
        )
