"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZIPMiddleware
import logging

from config import get_settings
from db import init_db

settings = get_settings()

# Setup logging
logging.basicConfig(level=settings.log_level)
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

    # Initialize database
    init_db()
    logger.info("Database initialized")

    # Middleware: CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_credentials,
        allow_methods=settings.cors_methods,
        allow_headers=settings.cors_headers,
    )

    # Middleware: Gzip compression
    app.add_middleware(GZIPMiddleware, minimum_size=1000)

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "ok", "version": settings.app_version}

    # Import and include routers (we'll create these next)
    from routes import auth, media, jobs, billing, users

    app.include_router(auth.router, prefix="/api/v1", tags=["auth"])
    app.include_router(media.router, prefix="/api/v1", tags=["media"])
    app.include_router(jobs.router, prefix="/api/v1", tags=["jobs"])
    app.include_router(billing.router, prefix="/api/v1", tags=["billing"])
    app.include_router(users.router, prefix="/api/v1", tags=["users"])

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
