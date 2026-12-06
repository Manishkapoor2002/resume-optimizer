"""Structured logging configuration with secret redaction."""

import logging
import re
from collections.abc import MutableMapping
from typing import Any, cast

import structlog

_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-or-v1-[A-Za-z0-9_-]+"),
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE),
]

_SENSITIVE_KEYS = {
    "api_key",
    "gemini_api_key",
    "x-goog-api-key",
    "openrouter_api_key",
    "authorization",
    "token",
    "secret",
}


def redact_secrets(value: Any) -> Any:
    """Recursively redact API keys and authorization tokens from log payloads."""
    if isinstance(value, str):
        sanitized = value
        for pattern in _SECRET_PATTERNS:
            if pattern.groups:
                sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
            else:
                sanitized = pattern.sub("[REDACTED]", sanitized)
        return sanitized
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else redact_secrets(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def _redact_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Structlog processor ensuring secrets never reach logs."""
    return {
        k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else redact_secrets(v))
        for k, v in event_dict.items()
    }


def configure_logging(*, debug: bool = False) -> None:
    """Configure structlog and standard library logging."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            _redact_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a named structlog logger."""
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))
