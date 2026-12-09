"""FastAPI application entrypoint with startup security validation and hardening middleware."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import SecurityMiddleware
from app.core.security import safe_resolve_within
from app.db.database import engine
from app.services.storage import StorageService

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Validate security invariants, initialize logging/storage, and dispose DB on exit."""
    configure_logging(debug=settings.debug)
    settings.validate_runtime_security()
    storage = StorageService()
    storage.ensure_base_dirs()
    logger.info(
        "Application started",
        app_name=settings.app_name,
        version=settings.app_version,
        app_env=settings.app_env,
    )
    yield
    await engine.dispose()
    logger.info("Application shutdown complete")


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    is_prod = settings.app_env == "production"
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
        expose_headers=["Content-Disposition"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)
    _mount_frontend_spa_if_enabled(app)
    return app


def _mount_frontend_spa_if_enabled(app: FastAPI) -> None:
    """Optionally serve built React SPA static assets for single-container deployments."""
    if not settings.serve_frontend:
        return
    dist_dir = Path(settings.frontend_dist_dir).resolve()
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        logger.warning(
            "SERVE_FRONTEND is enabled but dist index.html was not found",
            frontend_dist_dir=str(dist_dir),
        )
        return

    reserved_prefixes = ("api/", "storage/", "docs", "redoc", "openapi.json")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:
        normalized = full_path.lstrip("/")
        if normalized in {"api", "storage"} or normalized.startswith(reserved_prefixes):
            raise HTTPException(status_code=404, detail="Not Found")
        if normalized:
            candidate = safe_resolve_within(dist_dir, normalized)
            if candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index_file)


app = create_app()
