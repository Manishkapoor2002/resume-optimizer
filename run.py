#!/usr/bin/env python3
"""Cross-platform launcher for Resume Optimizer (Windows, macOS, and Linux)."""

from __future__ import annotations

import argparse
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"


def is_windows(sys_platform: str | None = None) -> bool:
    """Return True when running on Windows."""
    return (sys_platform or sys.platform).startswith("win")


def venv_bin_dir(backend_dir: Path, sys_platform: str | None = None) -> Path:
    """Return the virtual environment binary directory for the target OS."""
    sub = "Scripts" if is_windows(sys_platform) else "bin"
    return backend_dir / ".venv" / sub


def venv_executable(
    backend_dir: Path,
    name: str,
    sys_platform: str | None = None,
) -> Path:
    """Return the path to an executable inside backend/.venv."""
    filename = f"{name}.exe" if is_windows(sys_platform) and not name.endswith(".exe") else name
    return venv_bin_dir(backend_dir, sys_platform) / filename


def build_backend_env(
    base_env: Mapping[str, str] | None = None,
    sys_platform: str | None = None,
) -> dict[str, str]:
    """Build environment variables for backend subprocesses."""
    env = dict(os.environ if base_env is None else base_env)
    platform_name = sys_platform or sys.platform
    if platform_name == "darwin":
        homebrew_paths = "/opt/homebrew/lib:/usr/local/lib"
        existing = env.get("DYLD_FALLBACK_LIBRARY_PATH", "")
        if existing:
            if homebrew_paths not in existing:
                env["DYLD_FALLBACK_LIBRARY_PATH"] = f"{homebrew_paths}:{existing}"
        else:
            env["DYLD_FALLBACK_LIBRARY_PATH"] = homebrew_paths
    return env


def find_npm_executable(sys_platform: str | None = None) -> str:
    """Locate the npm executable on Windows, macOS, or Linux."""
    candidates = ["npm.cmd", "npm"] if is_windows(sys_platform) else ["npm"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise FileNotFoundError(
        "npm was not found on PATH. Install Node.js 20+ and re-open your terminal."
    )


def ensure_env_file(root_dir: Path) -> None:
    """Bootstrap .env from .env.example if it does not exist yet."""
    env_file = root_dir / ".env"
    example_file = root_dir / ".env.example"
    if env_file.is_file():
        return
    if example_file.is_file():
        print("[setup] .env not found; creating from .env.example...")
        shutil.copy2(example_file, env_file)
        print("[warn] Set GEMINI_API_KEY in .env before running AI tasks.")
        return
    raise FileNotFoundError(f"Missing .env and .env.example in {root_dir}")


def check_prerequisites(backend_dir: Path, frontend_dir: Path) -> tuple[Path, str]:
    """Verify backend venv and frontend node_modules are installed."""
    python_exe = venv_executable(backend_dir, "python")
    if not python_exe.is_file():
        if is_windows():
            hint = (
                "cd backend && uv venv --python 3.12 .venv && "
                "uv pip install --python .venv\\Scripts\\python.exe -e \".[dev]\""
            )
        else:
            hint = (
                "cd backend && uv venv --python 3.12 .venv && "
                "uv pip install --python .venv/bin/python -e \".[dev]\""
            )
        raise FileNotFoundError(
            f"Backend virtual environment not found at {python_exe}.\nRun: {hint}"
        )

    uvicorn_exe = venv_executable(backend_dir, "uvicorn")
    if not uvicorn_exe.is_file():
        raise FileNotFoundError(
            f"uvicorn not found in {venv_bin_dir(backend_dir)}. Install backend dependencies first."
        )

    if not (frontend_dir / "node_modules").is_dir():
        raise FileNotFoundError(
            f"Frontend dependencies missing in {frontend_dir / 'node_modules'}.\n"
            "Run: cd frontend && npm install"
        )

    npm_exe = find_npm_executable()
    return python_exe, npm_exe


def terminate_process(proc: subprocess.Popen[bytes] | None) -> None:
    """Terminate a subprocess and its child processes cleanly across platforms."""
    if proc is None or proc.poll() is not None:
        return

    if is_windows():
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)


def wait_for_backend_health(proc: subprocess.Popen[bytes], backend_port: int) -> bool:
    """Poll the backend health endpoint until it responds 200 OK or times out."""
    health_url = f"http://127.0.0.1:{backend_port}/api/v1/health"
    for _ in range(30):
        if proc.poll() is not None:
            print("[error] Backend process exited unexpectedly.", file=sys.stderr)
            return False
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(1)
    return False


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI options."""
    parser = argparse.ArgumentParser(
        description="Start database migrations, FastAPI backend, and Vite React frontend."
    )
    parser.add_argument(
        "--no-reload",
        action="store_true",
        help="Run Uvicorn without --reload",
    )
    parser.add_argument(
        "--skip-migrate",
        action="store_true",
        help="Skip 'alembic upgrade head' before startup",
    )
    parser.add_argument(
        "--backend-port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="Backend port (default: $PORT or 8000)",
    )
    parser.add_argument(
        "--frontend-port",
        type=int,
        default=int(os.environ.get("FRONTEND_PORT", "5173")),
        help="Frontend port (default: $FRONTEND_PORT or 5173)",
    )
    return parser.parse_args(argv)


def _run_migrations(
    python_exe: Path,
    backend_env: Mapping[str, str],
    skip_migrate: bool,
) -> int:
    """Run Alembic migrations unless skipped."""
    if skip_migrate:
        print("[db] Skipping migrations (--skip-migrate).")
        return 0
    print("[db] Running Alembic migrations (alembic upgrade head)...")
    migration = subprocess.run(
        [str(python_exe), "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=dict(backend_env),
        check=False,
    )
    return migration.returncode


def _popen_group_kwargs() -> dict[str, object]:
    """Return OS-appropriate process-group kwargs for clean shutdown."""
    if is_windows():
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}  # type: ignore[attr-defined]
    return {"start_new_session": True}


def _install_signal_handlers() -> None:
    """Register SIGINT/SIGTERM handlers that trigger KeyboardInterrupt."""

    def handle_signal(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_signal)


def main(argv: Sequence[str] | None = None) -> int:
    """Run migrations and supervise backend + frontend servers."""
    args = parse_args(argv)
    try:
        ensure_env_file(ROOT_DIR)
        python_exe, npm_exe = check_prerequisites(BACKEND_DIR, FRONTEND_DIR)
    except FileNotFoundError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1

    backend_env = build_backend_env()
    mig_code = _run_migrations(python_exe, backend_env, args.skip_migrate)
    if mig_code != 0:
        return mig_code

    uvicorn_cmd = [
        str(python_exe),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(args.backend_port),
    ]
    if not args.no_reload:
        uvicorn_cmd.append("--reload")

    popen_kwargs = _popen_group_kwargs()
    backend_proc: subprocess.Popen[bytes] | None = None
    frontend_proc: subprocess.Popen[bytes] | None = None
    _install_signal_handlers()

    try:
        print(f"[backend] Starting FastAPI on http://127.0.0.1:{args.backend_port} ...")
        backend_proc = subprocess.Popen(
            uvicorn_cmd,
            cwd=BACKEND_DIR,
            env=backend_env,
            **popen_kwargs,  # type: ignore[arg-type]
        )

        print(
            f"[backend] Waiting for health check at "
            f"http://127.0.0.1:{args.backend_port}/api/v1/health ..."
        )
        if not wait_for_backend_health(backend_proc, args.backend_port):
            print("[warn] Backend health endpoint did not respond within 30s; continuing.")
        else:
            print("[backend] Healthy.")

        frontend_env = dict(os.environ)
        frontend_env["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{args.backend_port}"

        print(f"[frontend] Starting Vite on http://localhost:{args.frontend_port} ...")
        frontend_proc = subprocess.Popen(
            [
                npm_exe,
                "run",
                "dev",
                "--",
                "--port",
                str(args.frontend_port),
                "--strictPort",
            ],
            cwd=FRONTEND_DIR,
            env=frontend_env,
            **popen_kwargs,  # type: ignore[arg-type]
        )

        print()
        print("====================================================")
        print(" Resume Optimizer is running!")
        print(f"  Frontend UI : http://localhost:{args.frontend_port}")
        print(f"  Backend API : http://127.0.0.1:{args.backend_port}/api/v1")
        print(f"  Health      : http://127.0.0.1:{args.backend_port}/api/v1/health")
        print("  Press Ctrl+C to stop both services cleanly.")
        print("====================================================")
        print()

        while backend_proc.poll() is None and frontend_proc.poll() is None:
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        print("\n[shutdown] Stopping Resume Optimizer...")
        return 0
    finally:
        terminate_process(frontend_proc)
        terminate_process(backend_proc)
        print("[shutdown] Done.")


if __name__ == "__main__":
    raise SystemExit(main())
