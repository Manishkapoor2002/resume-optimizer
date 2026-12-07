"""Standardized application exceptions and FastAPI error handlers."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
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


class GeminiError(AppError):
    """Base error for centralized Gemini API service failures."""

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


class GeminiNotConfiguredError(GeminiError):
    """Raised when GEMINI_API_KEY is missing."""

    def __init__(self) -> None:
        super().__init__(
            code="GEMINI_NOT_CONFIGURED",
            message="Gemini API key is not configured on the backend.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            retryable=False,
        )


class GeminiAuthError(GeminiError):
    """Raised when Gemini API rejects authentication (401/403)."""

    def __init__(
        self, message: str = "Gemini API authentication failed. Check your GEMINI_API_KEY."
    ) -> None:
        super().__init__(
            code="GEMINI_AUTH_FAILED",
            message=message,
            status_code=status.HTTP_502_BAD_GATEWAY,
            retryable=False,
        )


class GeminiRateLimitError(GeminiError):
    """Raised when Gemini API returns HTTP 429 rate limiting / quota exhaustion."""

    def __init__(
        self,
        message: str = "Gemini API rate limit or quota exceeded. Please retry shortly.",
        *,
        retryable: bool = True,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="GEMINI_RATE_LIMITED",
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            retryable=retryable,
            details=details,
        )


class GeminiModelUnavailableError(GeminiError):
    """Raised when the configured Gemini model is unavailable or rejects parameters."""

    def __init__(self, model: str, detail: str = "") -> None:
        msg = f"Configured Gemini model '{model}' is unavailable."
        if detail:
            msg = f"{msg} {detail}"
        super().__init__(
            code="GEMINI_MODEL_UNAVAILABLE",
            message=msg,
            status_code=status.HTTP_502_BAD_GATEWAY,
            retryable=False,
            details={"model": model},
        )


class GeminiTimeoutError(GeminiError):
    """Raised when a Gemini API request times out."""

    def __init__(self, timeout_seconds: int) -> None:
        super().__init__(
            code="GEMINI_TIMEOUT",
            message=f"Gemini API request timed out after {timeout_seconds}s.",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            retryable=True,
            details={"timeout_seconds": timeout_seconds},
        )


class GeminiMalformedResponseError(GeminiError):
    """Raised when Gemini returns an unparseable or schema-invalid response."""

    def __init__(
        self, message: str = "Gemini returned a malformed or invalid structured response."
    ) -> None:
        super().__init__(
            code="GEMINI_MALFORMED_RESPONSE",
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
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        headers: dict[str, str] = {}
        if (
            exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            and "retry_after_seconds" in exc.details
        ):
            headers["Retry-After"] = str(exc.details["retry_after_seconds"])
        response_payload = build_error_payload(
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            details=exc.details,
        )
        logger.warning(
            "Backend API error response",
            method=request.method,
            path=request.url.path,
            status_code=exc.status_code,
            response=response_payload,
        )
        return JSONResponse(
            status_code=exc.status_code,
            headers=headers,
            content=response_payload,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = jsonable_encoder(
            exc.errors(),
            custom_encoder={Exception: str},
        )
        return JSONResponse(
            status_code=422,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                retryable=False,
                details={"errors": safe_errors},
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
