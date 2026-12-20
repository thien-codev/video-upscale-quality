"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
import logging
from pathlib import Path

from .config import get_settings
from .db import init_db

settings = get_settings()

# Setup logging
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # Initialize database (dev only; deployments run `alembic upgrade head`)
    if settings.db_auto_create:
        init_db()
        logger.info("Database tables created (db_auto_create=true)")

    # Middleware: CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_credentials,
        allow_methods=settings.cors_methods,
        allow_headers=settings.cors_headers,
        expose_headers=["content-disposition"],
    )

    # Middleware: Gzip compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "ok", "version": settings.app_version}

    # Import and include routers
    from .routes import auth, jobs

    app.include_router(auth.router, prefix="/api/v1", tags=["auth"])
    app.include_router(jobs.router, prefix="/api/v1", tags=["jobs"])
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
