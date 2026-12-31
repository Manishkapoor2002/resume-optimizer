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
        gemini_api_key="AIzaTestKey123",
        gemini_default_model="gemini-3.5-flash-lite",
        gemini_analysis_model="gemini-4-hydrogen",
        gemini_scoring_model="",
    )
    registry = ModelRegistry(cfg)

    analysis_cfg = registry.get_task_config(AITask.ANALYSIS)
    scoring_cfg = registry.get_task_config(AITask.SCORING)

    assert analysis_cfg.model == "gemini-4-hydrogen"
    assert analysis_cfg.is_override is True
    assert scoring_cfg.model == "gemini-3.5-flash-lite"
    assert scoring_cfg.is_override is False
    assert scoring_cfg.temperature == 0.0


def test_gemini_configured_property() -> None:
    assert Settings(gemini_api_key="").gemini_configured is False
    assert Settings(gemini_api_key="   ").gemini_configured is False
    assert Settings(gemini_api_key="AIzaSyAbc123").gemini_configured is True


def test_redact_secrets_masks_keys_and_headers() -> None:
    payload = {
        "api_key": "AIzaSySuperSecretGeminiKey12345",
        "message": "Authorization: Bearer AIzaSyBearerSecret123456 failed",
        "nested": ["AIzaSyNestedSecretKey1234567890"],
    }
    redacted = redact_secrets(payload)
    assert redacted["api_key"] == "[REDACTED]"
    assert "AIzaSy" not in redacted["message"]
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


def test_cors_rejects_wildcard_and_invalid_origins() -> None:
    with pytest.raises(ValueError, match="Wildcard '\\*'"):
        Settings(cors_origins="*")

    with pytest.raises(ValueError, match="Wildcard '\\*'"):
        Settings(cors_origins='["*"]')

    with pytest.raises(ValueError, match="must start with http/https"):
        Settings(cors_origins='["ftp://bad.example.com"]')


def test_production_runtime_security_validation_fails_closed() -> None:
    bad_prod = Settings(
        _env_file=None, app_env="production", gemini_api_key="AIzaTest", auth_secret_key=""
    )
    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        bad_prod.validate_runtime_security()

    valid_prod = Settings(
        app_env="production",
        gemini_api_key="AIzaTestKey123",
        auth_secret_key="a-very-strong-production-secret-key-at-least-32-chars",
        cors_origins='["https://resume.example.com"]',
    )
    valid_prod.validate_runtime_security()


def test_redact_secrets_masks_jwts_and_passwords() -> None:
    payload = {
        "password": "MySecretPassword123!",
        "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMifQ.sigvalue123",
    }
    redacted = redact_secrets(payload)
    assert redacted["password"] == "[REDACTED]"
    assert "eyJ" not in str(redacted["token"])


def test_resolve_tesseract_cmd_windows_and_macos_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.documents import extractor

    monkeypatch.setattr(extractor.shutil, "which", lambda _cmd: None)

    win_exe = tmp_path / "Tesseract-OCR" / "tesseract.exe"
    win_exe.parent.mkdir(parents=True)
    win_exe.write_text("stub", encoding="utf-8")
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path))

    assert extractor.resolve_tesseract_cmd("tesseract", platform="win32") == str(win_exe)
    assert extractor.resolve_tesseract_cmd(str(win_exe), platform="linux") == str(win_exe)

    brew_bin = tmp_path / "opt-homebrew" / "tesseract"
    brew_bin.parent.mkdir(parents=True)
    brew_bin.write_text("stub", encoding="utf-8")
    monkeypatch.setattr(
        extractor,
        "_default_tesseract_candidates",
        lambda sys_platform: [brew_bin] if sys_platform == "darwin" else [],
    )
    assert extractor.resolve_tesseract_cmd("tesseract", platform="darwin") == str(brew_bin)
    assert extractor.resolve_tesseract_cmd("tesseract", platform="linux") is None


def test_run_py_cross_platform_helpers(tmp_path: Path) -> None:
    import importlib.util

    run_py_path = Path(__file__).resolve().parents[2] / "run.py"
    spec = importlib.util.spec_from_file_location("launcher_run", run_py_path)
    assert spec is not None and spec.loader is not None
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)

    assert launcher.venv_executable(tmp_path, "python", sys_platform="win32") == (
        tmp_path / ".venv" / "Scripts" / "python.exe"
    )
    assert launcher.venv_executable(tmp_path, "python", sys_platform="linux") == (
        tmp_path / ".venv" / "bin" / "python"
    )
    assert launcher.venv_executable(tmp_path, "python", sys_platform="darwin") == (
        tmp_path / ".venv" / "bin" / "python"
    )

    darwin_env = launcher.build_backend_env({}, sys_platform="darwin")
    assert darwin_env["DYLD_FALLBACK_LIBRARY_PATH"].startswith("/opt/homebrew/lib:/usr/local/lib")

    linux_env = launcher.build_backend_env({}, sys_platform="linux")
    assert "DYLD_FALLBACK_LIBRARY_PATH" not in linux_env
