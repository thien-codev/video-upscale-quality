"""Application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings from environment variables."""

    # App
    app_name: str = "Upscale API"
    app_version: str = "0.1.0"
    debug: bool = False
    environment: str = "development"

    # Server
    host: str = "0.0.0.0"
    port: int = 5000
    workers: int = 1

    # Database
    database_url: str = "postgresql://upscale:password@localhost:5432/upscale"
    # Dev convenience: create missing tables on startup. Deployments set this to
    # false and run `alembic upgrade head` instead.
    db_auto_create: bool = True
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "your-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiry_hours: int = 24  # legacy; access tokens now use jwt_access_minutes
    jwt_access_minutes: int = 15  # short-lived access token
    refresh_token_days: int = 30  # rotating refresh token, stored hashed

    # Google OAuth (set via environment only; never commit real values)
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_redirect_uri: str = "http://localhost:5001/auth/google/callback"
    frontend_url: str = "http://localhost:5173"
    # Mobile apps can receive the sign-in result on a custom-scheme deep link. Only exact
    # URIs listed here are allowed as `app_redirect` (anything else is rejected), e.g.
    # APP_DEEP_LINKS='["upscale://auth/callback"]'. Empty list = deep links disabled.
    app_deep_links: list[str] = ["upscale://auth/callback"]

    # CORS
    # Browser origins that may call the API. Set CORS_ORIGINS in production; native apps do not use CORS.
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000", "http://localhost:8000", "http://localhost:8080"]
    cors_credentials: bool = True
    cors_methods: list[str] = ["*"]
    cors_headers: list[str] = ["*"]

    # File Upload & Storage
    max_file_size_mb: int = 5000  # 5GB
    temp_dir: str = "/tmp/upscale/jobs"  # Temporary storage for jobs
    allowed_image_formats: list[str] = ["jpg", "jpeg", "png", "webp", "bmp"]
    allowed_video_formats: list[str] = ["mp4", "mov", "mkv", "webm"]
    file_retention_hours: int = 24  # Auto-delete files after 24 hours

    # Job file storage: "local" (files under temp_dir, single host / dev) or
    # "s3" (any S3-compatible service: AWS S3, MinIO, R2) so API and workers on
    # different machines share files.
    storage_backend: str = "local"
    s3_bucket: Optional[str] = None
    s3_prefix: str = ""
    s3_endpoint_url: Optional[str] = None  # e.g. http://minio:9000; empty for AWS
    s3_region: Optional[str] = None
    s3_access_key_id: Optional[str] = None
    s3_secret_access_key: Optional[str] = None
    # Where workers keep per-job scratch copies (default: system temp dir)
    worker_scratch_dir: Optional[str] = None

    # Processing
    # Repo-level scripts/ folder (packages/backend/src/config.py -> repo root)
    upscale_script_dir: str = str(Path(__file__).resolve().parents[3] / "scripts")
    max_concurrent_jobs: int = 10  # per-user ceiling on top of the plan's concurrent_jobs
    job_timeout_seconds: int = 3600  # 1 hour

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend_url: str = "redis://localhost:6379/2"

    # Stripe (optional, for phase 4)
    stripe_api_key: Optional[str] = None
    stripe_webhook_secret: Optional[str] = None

    # Logging: "json" for one JSON object per line (deployments), "text" for dev
    log_level: str = "INFO"
    log_format: str = "text"
    sentry_dsn: Optional[str] = None  # optional error tracking (needs sentry-sdk)

    # Email (password reset, email verification)
    email_backend: str = "console"  # console | smtp | memory
    email_from: str = "AI Media Studio <no-reply@localhost>"
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    password_reset_token_minutes: int = 60
    email_verify_token_hours: int = 48

    # Rate limits (issue #24). Fixed windows per IP or per user.
    rate_limit_enabled: bool = True
    rate_limit_backend: str = "memory"  # memory (one API process) | redis (shared by all workers)
    trust_proxy_headers: bool = False  # True only behind a proxy that sets X-Forwarded-For
    rate_limit_auth_per_minute: int = 10  # login, register, refresh, per IP
    rate_limit_jobs_per_minute_ip: int = 20  # job creation, per IP
    rate_limit_jobs_per_minute_user: int = 30  # job creation, per signed-in user
    guest_jobs_per_day: int = 5  # anonymous jobs per IP per UTC day

    # Admin: these emails are treated as admins in addition to users.is_admin
    admin_emails: list[str] = []

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
