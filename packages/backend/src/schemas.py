"""Pydantic schemas for request/response validation."""

from datetime import datetime
from pathlib import Path
from uuid import UUID
from typing import Literal, Optional, Any
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from .api_models import FileType, JobStatus, TransactionType, UtcDatetime


# ============================================================================
# Authentication Schemas
# ============================================================================

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]+$"


def check_password_strength(v: str) -> str:
    """8-72 bytes, at least one uppercase letter and one digit."""
    if len(v.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes")
    if not any(c.isupper() for c in v):
        raise ValueError("Password must contain at least one uppercase letter")
    if not any(c.isdigit() for c in v):
        raise ValueError("Password must contain at least one digit")
    return v


class UserRegisterRequest(BaseModel):
    """User registration request (username + email + password)."""

    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        return check_password_strength(v)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return check_password_strength(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return check_password_strength(v)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class UserLoginRequest(BaseModel):
    """Login with username or email plus password.

    `username` accepts either a username or an email address. `email` is kept
    for older clients.
    """

    username: Optional[str] = Field(None, min_length=1, max_length=255)
    email: Optional[str] = Field(None, min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)

    @model_validator(mode="after")
    def require_identifier(self):
        if not (self.username or self.email):
            raise ValueError("username or email is required")
        return self

    @property
    def identifier(self) -> str:
        return (self.username or self.email or "").strip()


class AuthConfigResponse(BaseModel):
    """Which sign-in methods are available."""

    password: bool = True
    google: bool


class TokenResponse(BaseModel):
    """Authentication token response. `access_token` is short-lived; trade
    `refresh_token` at POST /auth/refresh for a new pair (it rotates)."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int  # access token lifetime, seconds
    refresh_token: Optional[str] = None
    refresh_expires_in: Optional[int] = None  # seconds


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=1000)


class GoogleTokenRequest(BaseModel):
    """ID token from the Google Sign-In SDK on iOS or Android."""

    id_token: str = Field(min_length=20, max_length=8192)
    nonce: Optional[str] = Field(None, max_length=256)


class AppleSignInRequest(BaseModel):
    """Identity token from Sign in with Apple. Apple sends the name only to the app on the
    first sign-in, so the app forwards it."""

    identity_token: str = Field(min_length=20, max_length=8192)
    nonce: Optional[str] = Field(None, max_length=256)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)


class DeleteAccountRequest(BaseModel):
    """Password accounts confirm with their password; Google/Apple accounts send nothing."""

    password: Optional[str] = Field(None, max_length=255)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, min_length=20, max_length=1000)
    device_token: Optional[str] = Field(None, max_length=512, description="Push token of this phone: stop pushing to it")


class UserResponse(BaseModel):
    """User profile response."""

    id: UUID
    email: str
    username: Optional[str]
    auth_provider: str = "password"
    profile_picture_url: Optional[str] = None
    is_admin: bool = False
    email_verified: bool = False
    created_at: UtcDatetime
    # Wallet totals, so the app needs only one call on start (issue #30)
    subscription_credits: float = 0.0
    purchased_credits: float = 0.0
    total_credits: float = 0.0

    class Config:
        from_attributes = True




# ============================================================================
# Processing Job Schemas
# ============================================================================

class EnhancementConfig(BaseModel):
    """Enhancement configuration options."""

    scale_factor: int = Field(ge=2, le=8)  # 2x, 4x, 8x
    denoise_strength: Optional[float] = Field(0.5, ge=0.0, le=1.0)
    tile_size: Optional[int] = Field(256)

    # Enhancements
    denoise_enabled: bool = False
    face_enhance_enabled: bool = False
    restoration_enabled: bool = False

    # Video specific
    preserve_audio: bool = True
    output_format: Optional[str] = None  # 'mp4', 'mov', 'webm'


class CreateJobRequest(BaseModel):
    """Create processing job request."""

    media_id: UUID
    enhancement_config: EnhancementConfig


class ProcessingJobResponse(BaseModel):
    """Processing job response. Server file paths are never returned (issue #17)."""

    id: UUID
    status: JobStatus = Field(description=(
        "pending: created, waiting for a worker. queued: same as pending (accepted, never set by the API today). "
        "processing: a worker is running it. completed / failed / cancelled: final, the status never changes again."))
    job_type: Literal["image_upscale", "video_upscale"]
    input_filename: str
    input_file_type: FileType
    output_filename: Optional[str] = None  # name of the result file, set when completed
    result_available: bool = False  # True while the result file is still stored
    progress_percentage: int
    credits_reserved: float
    credits_consumed: float
    estimated_remaining_seconds: Optional[int]
    error_message: Optional[str]
    created_at: UtcDatetime
    started_at: Optional[UtcDatetime]
    completed_at: Optional[UtcDatetime]
    config: Optional[dict] = None  # Job configuration including output_format

    class Config:
        from_attributes = True

    @classmethod
    def from_job(cls, job) -> "ProcessingJobResponse":
        data = cls.model_validate(job)
        data.output_filename = Path(job.output_file_path).name if job.output_file_path else None
        data.result_available = bool(job.output_file_path) and job.files_deleted_at is None and job.status == "completed"
        if job.status == "completed" and job.files_deleted_at is not None:
            data.status = "expired"  # the result was deleted after the retention period (download answers 410)
        return data


class JobPage(BaseModel):
    """One page of jobs. next_cursor is null on the last page."""

    items: list[ProcessingJobResponse]
    next_cursor: Optional[str] = None


class JobCreatedResponse(ProcessingJobResponse):
    """Returned by job creation. `access_token` is set only for guest jobs: send it as
    X-Job-Token to read, download or cancel that job without an account (issue #18)."""

    access_token: Optional[str] = None


class BatchJobsResponse(BaseModel):
    count: int
    jobs: list[JobCreatedResponse]




# ============================================================================
# Billing & Credits Schemas
# ============================================================================

class TransactionItem(BaseModel):
    id: UUID
    type: TransactionType = Field(description="reserve = debit when a job starts, refund = credit back after a cancel "
                                              "or failure, consume = job finished (amount 0, the debit was the reserve), grant = welcome credits")
    amount: float = Field(description="Negative = credits taken from the wallet, positive = credits added")
    description: Optional[str] = None
    created_at: UtcDatetime


class TransactionPage(BaseModel):
    """One page of credit transactions, newest first."""

    items: list[TransactionItem]
    next_cursor: Optional[str] = None


class CreditWalletResponse(BaseModel):
    """Credit wallet response."""

    subscription_credits: float
    purchased_credits: float
    total_credits: float


class CreditTransaction(BaseModel):
    """Credit transaction response."""

    id: UUID
    transaction_type: str
    credit_amount: float
    balance_before: float
    balance_after: float
    description: Optional[str]
    created_at: UtcDatetime

    class Config:
        from_attributes = True


class PricingPlanResponse(BaseModel):
    """Pricing plan response."""

    id: UUID
    name: str
    monthly_price: float
    annual_price: float
    monthly_credits: int
    max_image_resolution: str
    max_video_resolution: str
    concurrent_jobs: int
    batch_size_limit: int
    features: dict

    class Config:
        from_attributes = True


class SubscriptionResponse(BaseModel):
    """Subscription response."""

    id: UUID
    plan_id: str
    status: str
    billing_cycle: str
    current_period_start: UtcDatetime
    current_period_end: UtcDatetime

    class Config:
        from_attributes = True


# ============================================================================
# Dashboard Schemas
# ============================================================================

class DashboardStatsResponse(BaseModel):
    """Dashboard statistics."""

    total_processed_images: int
    total_processed_videos: int
    total_processing_time_seconds: float
    current_subscription: SubscriptionResponse
    credit_wallet: CreditWalletResponse
    recent_jobs: list[ProcessingJobResponse]


class HealthCheckResponse(BaseModel):
    """API health check response."""

    status: str
    version: str
    database: str
    redis: str


# ============================================================================
# Error Schemas
# ============================================================================

class ErrorResponse(BaseModel):
    """Error response."""

    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ValidationErrorResponse(BaseModel):
    """Validation error response."""

    detail: list[dict[str, Any]]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
