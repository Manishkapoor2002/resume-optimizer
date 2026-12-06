"""Tests for configuration, model registry, logging redaction, and security helpers."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import redact_secrets
from app.core.security import mask_contact_pii, safe_resolve_within, sanitize_filename
from app.services.ai.model_config import AITask, ModelRegistry


def test_model_registry_falls_back_to_default() -> None:
    cfg = Settings(
        openrouter_api_key="test-key",
        openrouter_default_model="openai/gpt-4o-mini",
        openrouter_analysis_model="anthropic/claude-3.5-sonnet",
        openrouter_scoring_model="",
    )
    registry = ModelRegistry(cfg)

    analysis_cfg = registry.get_task_config(AITask.ANALYSIS)
    scoring_cfg = registry.get_task_config(AITask.SCORING)

    assert analysis_cfg.model == "anthropic/claude-3.5-sonnet"
    assert analysis_cfg.is_override is True
    assert scoring_cfg.model == "openai/gpt-4o-mini"
    assert scoring_cfg.is_override is False
    assert scoring_cfg.temperature == 0.0


def test_openrouter_configured_property() -> None:
    assert Settings(openrouter_api_key="").openrouter_configured is False
    assert Settings(openrouter_api_key="   ").openrouter_configured is False
    assert Settings(openrouter_api_key="sk-or-v1-abc").openrouter_configured is True


def test_redact_secrets_masks_keys_and_headers() -> None:
    payload = {
        "api_key": "sk-or-v1-supersecret12345",
        "message": "Authorization: Bearer sk-or-v1-abcdef123456 failed",
        "nested": ["sk-1234567890abcdef1234"],
    }
    redacted = redact_secrets(payload)
    assert redacted["api_key"] == "[REDACTED]"
    assert "sk-or-v1" not in redacted["message"]
    assert "[REDACTED]" in redacted["message"]
    assert redacted["nested"] == ["[REDACTED]"]


def test_sanitize_filename_and_path_traversal(tmp_path: Path) -> None:
    assert sanitize_filename("../../My Resume (Final)!.PDF") == "my-resume-final.pdf"

    safe_path = safe_resolve_within(tmp_path, "proj/file.pdf")
    assert safe_path == (tmp_path / "proj" / "file.pdf").resolve()

    with pytest.raises(AppError) as exc_info:
        safe_resolve_within(tmp_path, "../../etc/passwd")
    assert exc_info.value.code == "INVALID_PATH"


def test_settings_parses_env_example_cors_origins() -> None:
    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    cfg = Settings(_env_file=env_example)  # type: ignore[call-arg]
    assert cfg.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_mask_contact_pii() -> None:
    raw = "Jane Doe\nEmail: jane.doe@example.com | Phone: +1-555-234-5678\nSenior Engineer"
    masked = mask_contact_pii(raw)
    assert "jane.doe@example.com" not in masked
    assert "555-234-5678" not in masked
    assert "[EMAIL_REDACTED]" in masked
    assert "[PHONE_REDACTED]" in masked
