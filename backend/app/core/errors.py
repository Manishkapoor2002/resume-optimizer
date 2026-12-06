"""Standardized application exceptions and FastAPI error handlers."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger(__name__)


class AppError(Exception):
    """Base application exception producing the standard error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}


class NotFoundError(AppError):
    """Raised when a requested entity or file does not exist."""

    def __init__(
        self,
        message: str = "Resource not found.",
        *,
        code: str = "RESOURCE_NOT_FOUND",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            retryable=False,
            details=details,
        )


class ConflictError(AppError):
    """Raised when an operation conflicts with current project or lock state."""

    def __init__(
        self,
        message: str = "Operation conflicts with current state.",
        *,
        code: str = "CONFLICT",
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            retryable=retryable,
            details=details,
        )


class OperationInProgressError(ConflictError):
    """Raised when a concurrent project mutation is attempted while locked."""

    def __init__(self, project_id: str, operation: str = "operation") -> None:
        super().__init__(
            code="OPERATION_IN_PROGRESS",
            message=f"Another {operation} is already running for this project.",
            retryable=True,
            details={"project_id": project_id, "operation": operation},
        )


class OpenRouterError(AppError):
    """Base error for centralized OpenRouter AI service failures."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            retryable=retryable,
            details=details,
        )


class OpenRouterNotConfiguredError(OpenRouterError):
    """Raised when OpenRouter API key is missing."""

    def __init__(self) -> None:
        super().__init__(
            code="OPENROUTER_NOT_CONFIGURED",
            message="OpenRouter API key is not configured on the backend.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            retryable=False,
        )


class OpenRouterAuthError(OpenRouterError):
    """Raised when OpenRouter rejects authentication (401/403)."""

    def __init__(
        self, message: str = "OpenRouter authentication failed. Check your API key."
    ) -> None:
        super().__init__(
            code="OPENROUTER_AUTH_FAILED",
            message=message,
            status_code=status.HTTP_502_BAD_GATEWAY,
            retryable=False,
        )


class OpenRouterRateLimitError(OpenRouterError):
    """Raised when OpenRouter returns HTTP 429 rate limiting."""

    def __init__(
        self, message: str = "OpenRouter rate limit exceeded. Please retry shortly."
    ) -> None:
        super().__init__(
            code="OPENROUTER_RATE_LIMITED",
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            retryable=True,
        )


class OpenRouterModelUnavailableError(OpenRouterError):
    """Raised when the configured model is unavailable or unsupported."""

    def __init__(self, model: str, detail: str = "") -> None:
        msg = f"Configured OpenRouter model '{model}' is unavailable."
        if detail:
            msg = f"{msg} {detail}"
        super().__init__(
            code="OPENROUTER_MODEL_UNAVAILABLE",
            message=msg,
            status_code=status.HTTP_502_BAD_GATEWAY,
            retryable=False,
            details={"model": model},
        )


class OpenRouterTimeoutError(OpenRouterError):
    """Raised when an OpenRouter request times out."""

    def __init__(self, timeout_seconds: int) -> None:
        super().__init__(
            code="OPENROUTER_TIMEOUT",
            message=f"OpenRouter request timed out after {timeout_seconds}s.",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            retryable=True,
            details={"timeout_seconds": timeout_seconds},
        )


class OpenRouterMalformedResponseError(OpenRouterError):
    """Raised when the AI response cannot be parsed or validated against schema."""

    def __init__(
        self, message: str = "AI returned a malformed or invalid structured response."
    ) -> None:
        super().__init__(
            code="OPENROUTER_MALFORMED_RESPONSE",
            message=message,
            status_code=status.HTTP_502_BAD_GATEWAY,
            retryable=True,
        )


def build_error_payload(
    code: str,
    message: str,
    *,
    retryable: bool = False,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the standardized JSON error envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "retryable": retryable,
            "details": details or {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers returning the standard error envelope."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=exc.code,
                message=exc.message,
                retryable=exc.retryable,
                details=exc.details,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                retryable=False,
                details={"errors": exc.errors()},
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        detail_msg = exc.detail if isinstance(exc.detail, str) else "HTTP request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=f"HTTP_{exc.status_code}",
                message=detail_msg,
                retryable=exc.status_code >= 500 or exc.status_code == 429,
                details={} if isinstance(exc.detail, str) else {"detail": exc.detail},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception", error_type=type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred.",
                retryable=False,
            ),
        )
