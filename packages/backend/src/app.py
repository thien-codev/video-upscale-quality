"""FastAPI application factory."""

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
import logging
from pathlib import Path

from .config import get_settings
from .db import init_db
from .api_models import HealthResponse
from .upload_limits import UploadSizeLimitMiddleware
from .errors import ERROR_RESPONSES, install_error_handlers
from .logging_config import configure_logging, request_id_var

settings = get_settings()
configure_logging(settings)

# Setup logging
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.docs_are_enabled else None,
        redoc_url="/redoc" if settings.docs_are_enabled else None,
        openapi_url="/openapi.json" if settings.docs_are_enabled else None,
    )

    # Initialize database (dev only; deployments run `alembic upgrade head`)
    if settings.db_auto_create:
        init_db()
        logger.info("Database tables created (db_auto_create=true)")

    # Pricing plans are seeded (idempotently) so limits and billing have rows to use
    try:
        from .db import SessionLocal
        from .plans import seed_plans

        with SessionLocal() as db:
            seed_plans(db)
    except Exception as e:  # e.g. tables not migrated yet
        logger.warning(f"Could not seed pricing plans: {e}")

    install_error_handlers(app)

    # Middleware: CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_credentials,
        allow_methods=settings.cors_methods,
        allow_headers=settings.cors_headers,
        expose_headers=["content-disposition", "x-request-id"],
    )

    # Middleware: refuse oversized uploads while they arrive (issue #19)
    app.add_middleware(UploadSizeLimitMiddleware)

    # Middleware: Gzip compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    access_logger = logging.getLogger("upscale.access")

    @app.middleware("http")
    async def request_id_and_access_log(request: Request, call_next):
        """Tag every log line of a request with its id and write one access line."""
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            access_logger.info(
                "%s %s %s", request.method, request.url.path, status_code,
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            request_id_var.reset(token)

    # Health check endpoint
    @app.get("/health", response_model=HealthResponse)
    async def health_check():
        """Health check endpoint."""
        return {"status": "ok", "version": settings.app_version}

    # Import and include routers
    from .routes import auth, account, jobs, results, uploads, live, admin, billing, purchases, app_config

    app.include_router(auth.router, prefix="/api/v1", tags=["auth"], responses=ERROR_RESPONSES)
    app.include_router(account.router, prefix="/api/v1", tags=["auth"], responses=ERROR_RESPONSES)
    app.include_router(jobs.router, prefix="/api/v1", tags=["jobs"], responses=ERROR_RESPONSES)
    app.include_router(live.devices_router, prefix="/api/v1", tags=["devices"], responses=ERROR_RESPONSES)
    app.include_router(live.events_router, prefix="/api/v1", tags=["jobs"], responses=ERROR_RESPONSES)
    app.include_router(uploads.router, prefix="/api/v1", tags=["uploads"], responses=ERROR_RESPONSES)
    app.include_router(results.router, prefix="/api/v1", tags=["jobs"], responses=ERROR_RESPONSES)
    app.include_router(admin.router, prefix="/api/v1", tags=["admin"], responses=ERROR_RESPONSES)
    app.include_router(billing.router, prefix="/api/v1", tags=["billing"], responses=ERROR_RESPONSES)
    app.include_router(purchases.router, prefix="/api/v1", tags=["billing"], responses=ERROR_RESPONSES)
    app.include_router(app_config.router, prefix="/api/v1", tags=["app"], responses=ERROR_RESPONSES)
    # Google OAuth redirect target: /auth/google/callback (outside /api/v1)
    app.include_router(auth.google_router)

    # Serve static frontend files
    frontend_path = Path(__file__).parent.parent.parent / "frontend"
    if frontend_path.exists():
        app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="static")
        logger.info(f"Mounted static files from {frontend_path}")

    logger.info("FastAPI app created successfully")
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
