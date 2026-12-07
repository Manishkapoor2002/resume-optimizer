#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

if [[ "$(uname -s)" == "Darwin" ]]; then
  # Help WeasyPrint locate Homebrew native libraries (pango/cairo/gdk-pixbuf) on macOS.
  export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:/usr/local/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi

BACKEND_PORT="${PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
RELOAD_FLAG="--reload"
SKIP_MIGRATE=false

print_usage() {
  cat <<'EOF'
Usage: ./run.sh [options]

Starts database migrations, the FastAPI backend, and the Vite React frontend together.

Options:
  --no-reload             Run Uvicorn without --reload
  --skip-migrate          Skip 'alembic upgrade head' before startup
  --backend-port <port>   Backend port (default: $PORT or 8000)
  --frontend-port <port>  Frontend port (default: $FRONTEND_PORT or 5173)
  -h, --help              Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-reload)
      RELOAD_FLAG=""
      shift
      ;;
    --skip-migrate)
      SKIP_MIGRATE=true
      shift
      ;;
    --backend-port)
      BACKEND_PORT="${2:?Missing value for --backend-port}"
      shift 2
      ;;
    --frontend-port)
      FRONTEND_PORT="${2:?Missing value for --frontend-port}"
      shift 2
      ;;
    -h|--help)
      print_usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      print_usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  if [[ -f "$ROOT_DIR/.env.example" ]]; then
    echo "[setup] .env not found; creating from .env.example..."
    cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
    echo "[warn] Set GEMINI_API_KEY in .env before running AI tasks."
  else
    echo "[error] Missing .env and .env.example in $ROOT_DIR" >&2
    exit 1
  fi
fi

VENV_PYTHON="$BACKEND_DIR/.venv/bin/python"
VENV_ALEMBIC="$BACKEND_DIR/.venv/bin/alembic"
VENV_UVICORN="$BACKEND_DIR/.venv/bin/uvicorn"

if [[ ! -x "$VENV_PYTHON" || ! -x "$VENV_UVICORN" ]]; then
  echo "[error] Backend virtual environment not ready at $BACKEND_DIR/.venv" >&2
  echo "Run first-time setup:" >&2
  echo "  cd backend && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e '.[dev]'" >&2
  exit 1
fi

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "[error] Frontend dependencies missing at $FRONTEND_DIR/node_modules" >&2
  echo "Run first-time setup:" >&2
  echo "  cd frontend && npm install" >&2
  exit 1
fi

BACKEND_PID=""
FRONTEND_PID=""

terminate_pid() {
  local pid="$1"
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    pkill -TERM -P "$pid" 2>/dev/null || true
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  fi
}

cleanup() {
  local exit_code=$?
  trap - INT TERM EXIT
  echo ""
  echo "[stop] Shutting down Resume Optimizer..."
  terminate_pid "$FRONTEND_PID"
  terminate_pid "$BACKEND_PID"
  exit "$exit_code"
}

trap cleanup INT TERM EXIT

if [[ "$SKIP_MIGRATE" == "false" ]]; then
  echo "[db] Running Alembic migrations (alembic upgrade head)..."
  (cd "$BACKEND_DIR" && "$VENV_ALEMBIC" upgrade head)
fi

echo "[backend] Starting FastAPI on http://127.0.0.1:${BACKEND_PORT} ..."
(
  cd "$BACKEND_DIR"
  if [[ -n "$RELOAD_FLAG" ]]; then
    exec "$VENV_UVICORN" app.main:app --reload --port "$BACKEND_PORT"
  else
    exec "$VENV_UVICORN" app.main:app --port "$BACKEND_PORT"
  fi
) &
BACKEND_PID=$!

echo "[backend] Waiting for health check..."
READY=false
for _ in $(seq 1 40); do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "[error] Backend process exited unexpectedly." >&2
    exit 1
  fi
  if "$VENV_PYTHON" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${BACKEND_PORT}/api/v1/health', timeout=1)" 2>/dev/null; then
    READY=true
    break
  fi
  sleep 0.5
done

if [[ "$READY" != "true" ]]; then
  echo "[error] Backend did not become healthy on port ${BACKEND_PORT} within 20s." >&2
  exit 1
fi

echo "[frontend] Starting Vite dev server on http://localhost:${FRONTEND_PORT} ..."
(
  cd "$FRONTEND_DIR"
  export VITE_API_PROXY_TARGET="http://127.0.0.1:${BACKEND_PORT}"
  if [[ -x "./node_modules/.bin/vite" ]]; then
    exec ./node_modules/.bin/vite --port "$FRONTEND_PORT" --strictPort
  else
    exec npm run dev -- --port "$FRONTEND_PORT" --strictPort
  fi
) &
FRONTEND_PID=$!

echo ""
echo "===================================================="
echo " Resume Optimizer is running!"
echo "  Frontend UI : http://localhost:${FRONTEND_PORT}"
echo "  Backend API : http://127.0.0.1:${BACKEND_PORT}/api/v1"
echo "  Health      : http://127.0.0.1:${BACKEND_PORT}/api/v1/health"
echo "  Press Ctrl+C to stop both services cleanly."
echo "===================================================="
echo ""

# Portable process monitor (macOS ships Bash 3.2, which lacks `wait -n`).
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done

wait "$BACKEND_PID" 2>/dev/null || true
wait "$FRONTEND_PID" 2>/dev/null || true
