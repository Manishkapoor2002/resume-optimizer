"""Pure ASGI security middleware: request IDs, streaming body limits, and security headers."""

import uuid

import structlog
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.errors import build_error_payload

_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self'; "
    "object-src 'self' blob:; "
    "frame-src 'self' blob:; "
    "frame-ancestors 'self'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class _BodyTooLargeError(Exception):
    """Raised when streamed request bytes exceed settings.max_request_body_bytes."""


def _header_value(scope: Scope, target_name: bytes) -> str | None:
    for name, value in scope.get("headers", []):
        if bytes(name).lower() == target_name:
            return bytes(value).decode("latin-1")
    return None


def _apply_security_headers(headers: MutableHeaders, *, req_id: str, path: str) -> None:
    headers["X-Request-ID"] = req_id
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "SAMEORIGIN"
    headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    headers["Content-Security-Policy"] = _CSP_POLICY
    if settings.app_env == "production":
        headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if path.startswith(settings.api_prefix) and "cache-control" not in headers:
        headers["Cache-Control"] = "no-store"


def _validate_content_length(scope: Scope) -> JSONResponse | None:
    content_length = _header_value(scope, b"content-length")
    if not content_length:
        return None
    try:
        declared_bytes = int(content_length)
    except ValueError:
        return JSONResponse(
            status_code=400,
            content=build_error_payload("INVALID_CONTENT_LENGTH", "Invalid Content-Length."),
        )
    if declared_bytes > settings.max_request_body_bytes:
        return JSONResponse(
            status_code=413,
            content=build_error_payload(
                "REQUEST_TOO_LARGE",
                "Request payload exceeds maximum allowed size.",
                details={"max_bytes": settings.max_request_body_bytes},
            ),
        )
    return None


def _payload_too_large_response(*, req_id: str | None = None, path: str = "") -> JSONResponse:
    resp = JSONResponse(
        status_code=413,
        content=build_error_payload(
            "REQUEST_TOO_LARGE",
            "Request payload exceeds maximum allowed size.",
            details={"max_bytes": settings.max_request_body_bytes},
        ),
    )
    if req_id:
        _apply_security_headers(MutableHeaders(resp.headers), req_id=req_id, path=path)
    return resp


class _StreamingBodyState:
    """Tracks cumulative streamed request bytes and response start status."""

    def __init__(self, receive: Receive, send: Send, *, req_id: str, path: str) -> None:
        self._receive = receive
        self._send = send
        self._req_id = req_id
        self._path = path
        self.received_bytes = 0
        self.body_too_large = False
        self.response_started = False

    async def limited_receive(self) -> Message:
        message = await self._receive()
        if message["type"] == "http.request":
            self.received_bytes += len(message.get("body", b""))
            if self.received_bytes > settings.max_request_body_bytes:
                self.body_too_large = True
                raise _BodyTooLargeError
        return message

    async def send_wrapper(self, message: Message) -> None:
        if self.body_too_large:
            return
        if message["type"] == "http.response.start":
            self.response_started = True
            _apply_security_headers(
                MutableHeaders(scope=message), req_id=self._req_id, path=self._path
            )
        await self._send(message)


class SecurityMiddleware:
    """Pure ASGI middleware enforcing streaming body limits and HTTP security headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_id = _header_value(scope, b"x-request-id") or uuid.uuid4().hex
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=req_id)

        path = str(scope.get("path", ""))
        invalid_resp = _validate_content_length(scope)
        if invalid_resp is not None:
            await invalid_resp(scope, receive, send)
            return

        state = _StreamingBodyState(receive, send, req_id=req_id, path=path)
        try:
            await self.app(scope, state.limited_receive, state.send_wrapper)
        except _BodyTooLargeError:
            if state.response_started:
                raise

        if state.body_too_large and not state.response_started:
            await _payload_too_large_response(req_id=req_id, path=path)(scope, receive, send)
