"""Security utilities: filename sanitization, path traversal guard, and PII masking."""

import re
from pathlib import Path

from slugify import slugify

from app.core.errors import AppError

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}\b")


def sanitize_filename(filename: str) -> str:
    """Sanitize an uploaded filename, preserving its validated extension."""
    raw_name = Path(filename).name.strip()
    if not raw_name:
        return "resume"
    stem = Path(raw_name).stem
    suffix = Path(raw_name).suffix.lower()
    safe_stem = slugify(stem, max_length=80) or "resume"
    safe_suffix = re.sub(r"[^a-z0-9.]", "", suffix)
    return f"{safe_stem}{safe_suffix}"


def safe_resolve_within(base_dir: Path, target_path: Path | str) -> Path:
    """Resolve a path and enforce that it stays strictly inside base_dir."""
    resolved_base = base_dir.resolve()
    candidate = (
        (resolved_base / target_path).resolve()
        if not Path(target_path).is_absolute()
        else Path(target_path).resolve()
    )
    if candidate != resolved_base and resolved_base not in candidate.parents:
        raise AppError(
            code="INVALID_PATH",
            message="Access outside project storage directory is forbidden.",
            status_code=400,
        )
    return candidate


def mask_contact_pii(text: str) -> str:
    """Mask email addresses and phone numbers before sending text to external AI."""
    masked = _EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    return _PHONE_RE.sub("[PHONE_REDACTED]", masked)
