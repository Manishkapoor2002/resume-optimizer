#!/usr/bin/env python3
"""Cross-platform single executable unit test & check runner (Windows, macOS, Linux)."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_macos() -> bool:
    return sys.platform == "darwin"


def resolve_backend_python() -> Path:
    """Locate backend/.venv python across Windows, macOS, and Linux."""
    sub = "Scripts" if is_windows() else "bin"
    exe = "python.exe" if is_windows() else "python"
    candidate = BACKEND_DIR / ".venv" / sub / exe
    if candidate.is_file():
        return candidate
    return Path(sys.executable)


def resolve_npm() -> str:
    """Locate npm executable across Windows, macOS, and Linux."""
    candidates = ["npm.cmd", "npm"] if is_windows() else ["npm"]
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError(
        "npm not found on PATH. Install Node.js 20+ and re-open your terminal."
    )


def build_backend_env() -> dict[str, str]:
    """Prepare isolated OS-aware environment for backend tests."""
    env = dict(os.environ)
    # Prevent local .env AUTH_SECRET_KEY from leaking into Settings security validation tests.
    env["AUTH_SECRET_KEY"] = ""
    env["APP_ENV"] = "development"
    if is_macos():
        homebrew_paths = "/opt/homebrew/lib:/usr/local/lib"
        existing = env.get("DYLD_FALLBACK_LIBRARY_PATH", "")
        if homebrew_paths not in existing:
            env["DYLD_FALLBACK_LIBRARY_PATH"] = (
                f"{homebrew_paths}:{existing}" if existing else homebrew_paths
            )
    return env


def run_step(title: str, cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> int:
    print(f"\n==> {title}")
    print(f"    cwd: {cwd}")
    print(f"    cmd: {' '.join(cmd)}")
    completed = subprocess.run(cmd, cwd=str(cwd), env=env, check=False)
    return completed.returncode


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Resume Optimizer unit tests across Windows, macOS, and Linux."
    )
    parser.add_argument(
        "--backend-only",
        action="store_true",
        help="Run only backend pytest suite.",
    )
    parser.add_argument(
        "--frontend-only",
        action="store_true",
        help="Run only frontend Vitest suite.",
    )
    parser.add_argument(
        "--lint",
        action="store_true",
        help="Also run mypy, ruff, eslint, and TypeScript build checks.",
    )
    parser.add_argument(
        "pytest_args",
        nargs="*",
        help="Optional extra arguments forwarded to pytest (e.g. -k test_exports).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    os_name = platform.system()
    print(f"Resume Optimizer Test Runner | OS={os_name} ({sys.platform}) | Python={sys.version.split()[0]}")

    if args.backend_only and args.frontend_only:
        print("Error: --backend-only and --frontend-only cannot be used together.", file=sys.stderr)
        return 2

    run_backend = not args.frontend_only
    run_frontend = not args.backend_only
    failures: list[str] = []

    if run_backend:
        backend_py = resolve_backend_python()
        backend_env = build_backend_env()
        pytest_cmd = [str(backend_py), "-m", "pytest", "-q", *args.pytest_args]
        if run_step("Backend unit & API tests (pytest)", pytest_cmd, BACKEND_DIR, backend_env) != 0:
            failures.append("backend:pytest")

        if args.lint:
            if run_step(
                "Backend static type check (mypy)",
                [str(backend_py), "-m", "mypy", "app"],
                BACKEND_DIR,
                backend_env,
            ) != 0:
                failures.append("backend:mypy")
            if run_step(
                "Backend linter (ruff)",
                [str(backend_py), "-m", "ruff", "check", "app", "tests"],
                BACKEND_DIR,
                backend_env,
            ) != 0:
                failures.append("backend:ruff")

    if run_frontend:
        npm_exe = resolve_npm()
        if run_step("Frontend unit tests (vitest)", [npm_exe, "test"], FRONTEND_DIR) != 0:
            failures.append("frontend:vitest")

        if args.lint:
            if run_step("Frontend linter (eslint)", [npm_exe, "run", "lint"], FRONTEND_DIR) != 0:
                failures.append("frontend:eslint")
            if run_step("Frontend typecheck & build", [npm_exe, "run", "build"], FRONTEND_DIR) != 0:
                failures.append("frontend:build")

    print("\n" + "=" * 60)
    if failures:
        print(f"FAILED checks: {', '.join(failures)}")
        return 1
    print("ALL SELECTED CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
