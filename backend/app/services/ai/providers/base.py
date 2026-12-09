"""Abstract base class for AI providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


@dataclass(frozen=True)
class AICompletionResult:
    """Normalized completion payload and token telemetry."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class AIProvider(ABC):
    """Abstract base class for AI providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique identifier for this provider (e.g., 'gemini', 'nemotron')."""
        ...

    @abstractmethod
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
        """Send a generation request and return normalized result."""
        ...

    @abstractmethod
    async def test_connection(self, model: str) -> AICompletionResult:
        """Perform a lightweight connectivity check."""
        ...

    @abstractmethod
    def supports_json_schema(self) -> bool:
        """Whether the provider supports structured JSON schema validation."""
        ...

    @abstractmethod
    def supports_thinking_config(self) -> bool:
        """Whether the provider supports thinking/reasoning configuration."""
        ...


class ProviderError(Exception):
    """Base exception for provider errors."""

    def __init__(
        self,
        message: str,
        code: str,
        status_code: int = 502,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}


class ProviderAuthError(ProviderError):
    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, "PROVIDER_AUTH_ERROR", status_code=401, retryable=False)


class ProviderRateLimitError(ProviderError):
    def __init__(
        self, message: str = "Rate limit exceeded", quota_exhausted: bool = False
    ) -> None:
        super().__init__(
            message,
            "PROVIDER_RATE_LIMITED",
            status_code=429,
            retryable=not quota_exhausted,
            details={"quota_exhausted": quota_exhausted},
        )


class ProviderModelUnavailableError(ProviderError):
    def __init__(self, model: str, message: str | None = None) -> None:
        super().__init__(
            message or f"Model '{model}' is not available",
            "PROVIDER_MODEL_UNAVAILABLE",
            status_code=404,
            retryable=False,
            details={"model": model},
        )


class ProviderMalformedResponseError(ProviderError):
    def __init__(self, message: str = "Provider returned an empty completion payload") -> None:
        super().__init__(
            message, "PROVIDER_MALFORMED_RESPONSE", status_code=502, retryable=True
        )


class ProviderTimeoutError(ProviderError):
    def __init__(self, timeout_seconds: int) -> None:
        super().__init__(
            f"Request timed out after {timeout_seconds} seconds",
            "PROVIDER_TIMEOUT",
            status_code=504,
            retryable=True,
        )


class ProviderConnectionError(ProviderError):
    def __init__(self, message: str = "Unable to connect to provider") -> None:
        super().__init__(
            message, "PROVIDER_CONNECTION_ERROR", status_code=503, retryable=True
        )


class ProviderServerError(ProviderError):
    def __init__(self, message: str, status_code: int = 503, detail: str | None = None) -> None:
        super().__init__(
            message,
            "PROVIDER_SERVER_ERROR",
            status_code=status_code,
            retryable=True,
            details={"provider_status": status_code, "provider_message": detail},
        )
