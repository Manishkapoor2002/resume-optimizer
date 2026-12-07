"""Authenticated symmetric encryption helpers for user-supplied API credentials."""

import base64
import contextlib
import os
import secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import status

from app.core.config import settings
from app.core.errors import AppError

_INSECURE_DEFAULTS = {
    "",
    "change-me",
    "change-me-in-production-use-at-least-32-random-bytes",
    "secret",
    "dev-secret",
}
_HKDF_SALT = b"resume-optimizer-byok-fernet-v1"
_HKDF_INFO = b"user-gemini-api-key"


def _resolve_master_secret() -> bytes:
    configured = settings.auth_secret_key.strip()
    if configured and configured not in _INSECURE_DEFAULTS:
        return configured.encode("utf-8")

    if settings.app_env == "development":
        key_file = settings.storage_path / ".dev_master.key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if key_file.is_file():
            existing = key_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing.encode("utf-8")
        generated = secrets.token_urlsafe(48)
        key_file.write_text(generated, encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(key_file, 0o600)
        return generated.encode("utf-8")

    return settings.effective_auth_secret.encode("utf-8")


@lru_cache(maxsize=8)
def _build_fernet(master_secret: bytes) -> Fernet:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_HKDF_SALT,
        info=_HKDF_INFO,
    )
    derived = base64.urlsafe_b64encode(hkdf.derive(master_secret))
    return Fernet(derived)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret string using authenticated Fernet encryption."""
    cleaned = plaintext.strip()
    if not cleaned:
        raise AppError(
            code="INVALID_API_KEY",
            message="Gemini API key cannot be empty.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    fernet = _build_fernet(_resolve_master_secret())
    return fernet.encrypt(cleaned.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored user API credential, raising an actionable error on key mismatch."""
    fernet = _build_fernet(_resolve_master_secret())
    try:
        return fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise AppError(
            code="USER_API_KEY_INVALID",
            message=(
                "Saved personal Gemini API key could not be decrypted. "
                "Please re-enter your API key in Settings."
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
            retryable=False,
        ) from exc


def format_key_hint(api_key: str) -> str:
    """Return a non-sensitive suffix hint without exposing key prefix or body."""
    cleaned = api_key.strip()
    if len(cleaned) >= 8:
        return f"...{cleaned[-4:]}"
    return "****"
