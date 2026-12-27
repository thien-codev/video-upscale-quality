"""Application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import model_validator
from pydantic_settings import BaseSettings

# Secrets that ship in the repo, compose files or docs. Never acceptable in production.
KNOWN_DEFAULT_JWT_SECRETS = {
    "your-secret-key-change-in-production",
    "dev-secret-key-change-in-production",
    "your-super-secret-jwt-key-change-in-production",
    "test-secret", "secret", "changeme", "change-me", "dev-secret", "jwt-secret", "password",
}
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Application settings from environment variables."""

    # App
    app_name: str = "Upscale API"
    app_version: str = "0.1.0"
    debug: bool = False
    environment: str = "development"
    # DOCS_ENABLED: serve /docs, /redoc and /openapi.json. Unset = on, except in production.
    docs_enabled: Optional[bool] = None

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

    # Native sign-in (issue #15). A Google ID token must be issued to one of these client IDs.
    google_ios_client_id: Optional[str] = None
    google_android_client_id: Optional[str] = None
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    # Sign in with Apple: the app's bundle ID(s) and/or Services ID (the token's audience)
    apple_client_ids: list[str] = []
    apple_jwks_url: str = "https://appleid.apple.com/auth/keys"

    # In-app purchases (issue #27): App Store Server API and Google Play Developer API
    apple_iap_bundle_id: Optional[str] = None
    apple_iap_issuer_id: Optional[str] = None
    apple_iap_key_id: Optional[str] = None
    apple_iap_private_key: Optional[str] = None  # the .p8 contents (or set APPLE_IAP_PRIVATE_KEY_PATH)
    apple_iap_private_key_path: Optional[str] = None
    apple_iap_environment: str = "sandbox"  # sandbox | production
    google_play_package_name: Optional[str] = None
    google_play_service_account_file: Optional[str] = None  # service account JSON path
    google_play_notification_secret: Optional[str] = None  # ?secret= on the Pub/Sub push URL for refunds
    # credits granted per store product id, e.g. {"credits_100": 100, "credits_500": 500}
    iap_credit_products: dict[str, int] = {"credits_100": 100, "credits_500": 500, "credits_1500": 1500}

    # Push notifications (issue #20)
    push_backend: str = "log"  # log (dev: only logs) | fcm | apns | both
    fcm_project_id: Optional[str] = None
    fcm_service_account_file: Optional[str] = None
    apns_key_id: Optional[str] = None
    apns_team_id: Optional[str] = None
    apns_bundle_id: Optional[str] = None
    apns_private_key_path: Optional[str] = None
    apns_use_sandbox: bool = True

    # Signed result URLs (issue #21): HMAC secret (falls back to JWT_SECRET) and lifetime
    public_base_url: Optional[str] = None  # e.g. https://api.example.com, used in signed URLs behind a proxy
    signed_url_secret: Optional[str] = None
    signed_url_ttl_seconds: int = 300

    # Live job status over SSE (issue #20)
    sse_poll_seconds: float = 1.0
    sse_max_seconds: int = 3600

    # Uploads (issue #19)
    upload_session_ttl_hours: int = 24
    upload_chunk_max_mb: int = 64

    # CORS
    # Browser origins that may call the API. Set CORS_ORIGINS in production; native apps do not use CORS.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://localhost:8000", "http://localhost:8080"]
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
    # Reaper (beat task): jobs the workers lost are failed and refunded after these times.
    reaper_interval_seconds: int = 300
    reaper_processing_timeout_minutes: int = 60  # status=processing for longer than this
    reaper_pending_timeout_minutes: int = 15  # pending and no longer in the broker for longer than this
    # Upload content checks (before any credit is charged)
    max_image_pixels: int = 100_000_000  # decoded size of an input image (decompression-bomb guard)
    # UPSCALE_MODE=cpu runs the small Real-ESRGAN model on the CPU: larger inputs are refused (image_too_large)
    cpu_ai_max_input_pixels: int = 16_000_000
    upscale_mode: str = "gpu"  # UPSCALE_MODE: cpu or gpu
    max_video_duration_seconds: int = 7200
    # Output cap: the longest/shortest side of the largest result (4K UHD), orientation aware
    max_output_long_side: int = 3840
    max_output_short_side: int = 2160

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

    # Mobile app config served at /api/v1/app/config (issue #25). Apps older than
    # minimum_app_version must show an "update required" screen.
    minimum_app_version: str = "1.0.0"
    latest_app_version: str = "1.0.0"
    ios_store_url: Optional[str] = None
    android_store_url: Optional[str] = None

    # Rate limits (issue #24). Fixed windows per IP or per user.
    rate_limit_enabled: bool = True
    # auto: Redis when REDIS_URL is set in the environment (shared by every API process), else memory.
    # memory: this process only. redis: always Redis. Redis errors fall back to memory, never to "no limit".
    rate_limit_backend: str = "auto"
    # X-Forwarded-For is believed only when the direct peer is one of TRUSTED_PROXIES
    # (comma separated IPs or CIDRs, e.g. "10.0.0.0/8,172.16.0.0/12"). Empty = never believed.
    trusted_proxies: str = ""
    # Legacy switch: true without TRUSTED_PROXIES trusts the header from any peer (logs a warning).
    trust_proxy_headers: bool = False
    rate_limit_auth_per_minute: int = 10  # login, register, refresh, per IP
    rate_limit_jobs_per_minute_ip: int = 20  # job creation, per IP
    rate_limit_jobs_per_minute_user: int = 30  # job creation, per signed-in user
    guest_jobs_per_day: int = 5  # anonymous jobs per IP per UTC day

    # Admin: these emails are treated as admins in addition to users.is_admin
    admin_emails: list[str] = []

    @property
    def docs_are_enabled(self) -> bool:
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.environment.strip().lower() not in ("production", "prod")

    @model_validator(mode="after")
    def _refuse_weak_secrets_in_production(self):
        """S1: a public default JWT secret lets anyone mint tokens for any user (admins included)."""
        if self.environment.strip().lower() not in ("production", "prod"):
            return self
        secret = (self.jwt_secret or "").strip()
        problems = []
        if secret.lower() in KNOWN_DEFAULT_JWT_SECRETS or "change-in-production" in secret.lower():
            problems.append("JWT_SECRET is a known default value")
        if len(secret) < MIN_SECRET_LENGTH:
            problems.append(f"JWT_SECRET is shorter than {MIN_SECRET_LENGTH} characters")
        if self.signed_url_secret and len(self.signed_url_secret) < MIN_SECRET_LENGTH:
            problems.append(f"SIGNED_URL_SECRET is shorter than {MIN_SECRET_LENGTH} characters")
        if problems:
            raise ValueError("Refusing to start with ENVIRONMENT=production: " + "; ".join(problems)
                             + ". Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
        return self

    @property
    def apple_iap_configured(self) -> bool:
        return bool(self.apple_iap_bundle_id and self.apple_iap_key_id and self.apple_iap_issuer_id
                    and (self.apple_iap_private_key or self.apple_iap_private_key_path))

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
