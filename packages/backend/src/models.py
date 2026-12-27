"""SQLAlchemy ORM models."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, String, Integer, BigInteger, Float, Boolean, DateTime, ForeignKey, Text, JSON, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql.expression import false as sql_false

from .db import Base


class User(Base):
    """User account."""

    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(255), unique=True, nullable=True)
    # bcrypt hash; NULL for accounts that only sign in with Google
    password_hash = Column(String(255), nullable=True)
    # Google OpenID Connect subject ID ("sub" claim); NULL for password-only accounts
    google_sub = Column(String(255), unique=True, nullable=True, index=True)
    # Sign in with Apple "sub" claim; NULL for accounts that never used Apple (issue #15)
    apple_sub = Column(String(255), unique=True, nullable=True, index=True)
    auth_provider = Column(String(50), default="password", nullable=False)  # 'password', 'google' or 'apple'
    profile_picture_url = Column(String(1024), nullable=True)  # Profile picture from Google or other providers
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False, nullable=False, server_default=sql_false())
    email_verified = Column(Boolean, default=False, nullable=False, server_default=sql_false())
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    processing_jobs = relationship("ProcessingJob", back_populates="user", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="user", cascade="all, delete-orphan")
    credit_wallet = relationship("CreditWallet", back_populates="user", uselist=False, cascade="all, delete-orphan")
    credit_transactions = relationship("CreditTransaction", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"


class AuthToken(Base):
    """Single-use, expiring token for password reset or email verification.
    Only a SHA-256 hash of the token is stored."""

    __tablename__ = "auth_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose = Column(String(32), nullable=False)  # 'password_reset' | 'email_verify'
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Device(Base):
    """A phone that can receive push notifications (issue #20). One row per push token."""

    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    platform = Column(String(16), nullable=False)  # 'ios' (APNs token) | 'android' (FCM token)
    token = Column(String(512), nullable=False, unique=True)
    app_version = Column(String(32), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class UploadSession(Base):
    """A resumable upload (issue #19): the client sends the file in chunks at known offsets and
    can continue after a dropped connection from `offset`. Partial data lives on the API host's
    disk until POST /uploads/{id}/complete turns it into a job."""

    __tablename__ = "upload_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    # Guest sessions: SHA-256 of the token returned at creation (also becomes the job's token)
    token_hash = Column(String(64), nullable=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    size = Column(BigInteger, nullable=False)  # declared total size in bytes
    offset = Column(BigInteger, default=0, nullable=False)  # bytes received so far
    params = Column(JSON, nullable=False)  # scale, denoise, sharpening, face_enhance_enabled, output_format
    job_id = Column(UUID(as_uuid=True), nullable=True)  # set once completed (so completing twice is safe)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False, index=True)


class RefreshToken(Base):
    """Rotating refresh token (issue #14). Only its SHA-256 is stored. Each refresh
    marks the token used and issues one in the same family; reusing a used token
    revokes the whole family (a stolen token cannot keep working)."""

    __tablename__ = "refresh_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    family_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ProcessingJob(Base):
    """Processing job for upscaling/enhancement. Files live in job storage (local or S3) until retention_until."""

    __tablename__ = "processing_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)  # nullable for free tier (unauthenticated) users
    # Guest jobs: SHA-256 of the random access token returned at creation (issue #18).
    # The token itself is never stored.
    access_token_hash = Column(String(64), nullable=True, index=True)
    # Set (once, atomically) when the finished/failed push went out, so a state is announced once (issue #20)
    push_sent_at = Column(DateTime, nullable=True)
    # Client-chosen Idempotency-Key (per user and file index), so a retried upload returns the job it made (issue #28)
    idempotency_key = Column(String(255), nullable=True)

    job_type = Column(String(50), nullable=False)  # 'image_upscale', 'video_upscale'
    status = Column(String(50), default="pending", nullable=False, index=True)  # pending, queued, processing, completed, failed

    # Input file: storage key jobs/{job_id}/input/{filename} (see storage.py)
    input_filename = Column(String(255), nullable=False)
    input_file_type = Column(String(50), nullable=False)  # 'image' or 'video'
    input_file_path = Column(String(1024), nullable=False)

    # Output file: storage key jobs/{job_id}/output/{filename}
    output_file_path = Column(String(1024), nullable=True)

    # Configuration
    config = Column(JSON, nullable=False)  # {'scale': 4, 'denoise_strength': 0.5, ...}
    selected_enhancements = Column(JSON, nullable=True)  # {'denoise': true, 'face_enhance': false}

    # Processing
    processing_provider = Column(String(50), nullable=True)  # 'local_gpu', 'local_cpu'
    worker_id = Column(String(255), nullable=True)

    # Credits & Billing
    credits_reserved = Column(Float, default=0.0, nullable=False)
    credits_consumed = Column(Float, default=0.0, nullable=False)

    # Progress & Timing
    progress_percentage = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    processing_time_seconds = Column(Float, nullable=True)
    estimated_remaining_seconds = Column(Integer, nullable=True)

    # Retention & Auto-cleanup
    retention_until = Column(DateTime, nullable=False)  # Files auto-deleted after this time
    files_deleted_at = Column(DateTime, nullable=True)  # Set when cleanup removed the files

    # Error Handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="processing_jobs")
    events = relationship("JobEvent", back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_user_status", "user_id", "status"),
        Index("idx_status_created", "status", "created_at"),
        Index("idx_retention_until", "retention_until"),  # For cleanup queries
        Index("uq_jobs_user_idempotency", "user_id", "idempotency_key", unique=True),
    )

    def __repr__(self):
        return f"<ProcessingJob(id={self.id}, status={self.status})>"


class JobEvent(Base):
    """Job progress events for real-time updates."""

    __tablename__ = "job_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_id = Column(UUID(as_uuid=True), ForeignKey("processing_jobs.id"), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)  # 'started', 'progress', 'completed', 'failed'
    progress_percentage = Column(Integer, nullable=True)
    message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    job = relationship("ProcessingJob", back_populates="events")

    def __repr__(self):
        return f"<JobEvent(id={self.id}, event_type={self.event_type})>"


class Subscription(Base):
    """User subscription plan."""

    __tablename__ = "subscriptions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, unique=True)
    plan_id = Column(String(50), nullable=False)  # 'free', 'pro', 'studio'
    status = Column(String(50), default="active", nullable=False)  # 'active', 'cancelled', 'expired'
    billing_cycle = Column(String(50), nullable=False)  # 'monthly', 'annual'

    current_period_start = Column(DateTime, nullable=False)
    current_period_end = Column(DateTime, nullable=False)

    external_subscription_id = Column(String(255), nullable=True)  # Stripe subscription ID

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="subscriptions")

    def __repr__(self):
        return f"<Subscription(user_id={self.user_id}, plan={self.plan_id})>"


class CreditWallet(Base):
    """User credit balance."""

    __tablename__ = "credit_wallets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, unique=True)

    subscription_credits = Column(Float, default=0.0, nullable=False)
    purchased_credits = Column(Float, default=0.0, nullable=False)

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="credit_wallet")

    @property
    def total_credits(self) -> float:
        """Total available credits."""
        return round(self.subscription_credits + self.purchased_credits, 2)

    def __repr__(self):
        return f"<CreditWallet(user_id={self.user_id}, total={self.total_credits})>"


class CreditTransaction(Base):
    """Immutable credit transaction ledger."""

    __tablename__ = "credit_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    # NULL after the account is deleted: the ledger row is kept, anonymized (issue #26)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    job_id = Column(UUID(as_uuid=True), ForeignKey("processing_jobs.id"), nullable=True)

    transaction_type = Column(String(50), nullable=False)  # 'grant', 'reserve', 'consume', 'refund', 'subscription_grant', 'purchase', 'admin_adjustment'
    credit_amount = Column(Float, nullable=False)
    balance_before = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)

    reference_id = Column(String(255), nullable=True)  # Payment/subscription ref
    description = Column(Text, nullable=True)
    expires_at = Column(DateTime, nullable=True)  # When credits expire

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    user = relationship("User", back_populates="credit_transactions")

    __table_args__ = (
        Index("idx_user_created", "user_id", "created_at"),
    )

    def __repr__(self):
        return f"<CreditTransaction(id={self.id}, type={self.transaction_type})>"


class PricingPlan(Base):
    """Subscription pricing plans."""

    __tablename__ = "pricing_plans"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(50), unique=True, nullable=False, index=True)

    monthly_price = Column(Float, nullable=False)
    annual_price = Column(Float, nullable=False)
    monthly_credits = Column(Integer, nullable=False)

    max_image_resolution = Column(String(50), nullable=False)  # 'hd', '2k', '4k', '8k'
    max_video_resolution = Column(String(50), nullable=False)
    concurrent_jobs = Column(Integer, nullable=False)
    batch_size_limit = Column(Integer, nullable=False)

    features = Column(JSON, nullable=False)  # {'denoising': true, 'face_enhance': false}

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<PricingPlan(name={self.name})>"


class Payment(Base):
    """Payment records."""

    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)  # NULL after account deletion

    amount = Column(Float, nullable=False)
    currency = Column(String(3), default="USD", nullable=False)
    payment_type = Column(String(50), nullable=False)  # 'subscription', 'credit_purchase'
    status = Column(String(50), nullable=False)  # 'pending', 'completed', 'failed'

    external_id = Column(String(255), unique=True, nullable=True, index=True)  # Stripe payment ID
    external_data = Column(JSON, nullable=True)  # Full Stripe response

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User")

    def __repr__(self):
        return f"<Payment(id={self.id}, status={self.status})>"
