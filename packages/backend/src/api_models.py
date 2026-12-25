"""Response models for routes that returned plain dicts, so /openapi.json describes every
response and a typed client can be generated (issue #25)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

# Every value the code can write. "queued" is accepted by the worker and counted as active, but the
# API never sets it today (jobs go pending -> processing), so clients should treat it like "pending".
JobStatus = Literal["pending", "queued", "processing", "completed", "failed", "cancelled"]
JOB_STATUSES: tuple = JobStatus.__args__
ACTIVE_JOB_STATUSES = ("pending", "queued", "processing")
TERMINAL_JOB_STATUSES = ("completed", "failed", "cancelled")

FileType = Literal["image", "video"]

# Values written to credit_transactions.transaction_type
TransactionType = Literal["grant", "reserve", "consume", "refund", "purchase", "purchase_refund",
                          "subscription_grant", "admin_adjustment"]


class MessageResponse(BaseModel):
    message: str


class EmailMessageResponse(BaseModel):
    message: str
    email: str


class HealthResponse(BaseModel):
    status: str
    version: str


class SupportedScaleOption(BaseModel):
    scale: int = Field(description="Upscale factor, e.g. 4 for 4x", examples=[4])
    label: str = Field(description="Name of the output quality", examples=["4K"])
    resolution: str = Field(description="Output size for a 960x540 (video) / 640x360 (image) source, WxH",
                            examples=["3840x2160"])


class SupportedScalesResponse(BaseModel):
    supported_scales: list[int] = Field(description="Scale factors the server accepts for this file type",
                                        examples=[[2, 3, 4]])
    options: list[SupportedScaleOption] = Field(description="One entry per supported scale, same order")


class DeleteJobsResponse(BaseModel):
    deleted_count: int
    message: str


class CreditBreakdownItem(BaseModel):
    item: str = Field(examples=["Base cost"])
    credits: float = Field(description="Credits for this line. The lines add up to credits_required.", examples=[10.0])


class CreditEstimateResponse(BaseModel):
    credits_required: float = Field(examples=[23.5])
    breakdown: list[CreditBreakdownItem]


class WalletResponse(BaseModel):
    subscription_credits: float = Field(description="Credits from the plan; used first", examples=[20.0])
    purchased_credits: float = Field(description="Credits bought or granted; never expire", examples=[10.0])
    total_credits: float = Field(description="subscription_credits + purchased_credits", examples=[30.0])


# ---- billing ----

class PlanOut(BaseModel):
    id: str
    name: str
    monthly_price: float
    annual_price: float
    monthly_credits: int
    max_image_resolution: str
    max_video_resolution: str
    concurrent_jobs: int
    batch_size_limit: int


class CreditPackOut(BaseModel):
    id: str
    credits: int
    price: float


class PlansResponse(BaseModel):
    plans: list[PlanOut]
    credit_packs: list[CreditPackOut]
    checkout_enabled: bool


class SubscriptionOut(BaseModel):
    plan: str
    status: str
    billing_cycle: Optional[str] = None
    current_period_end: Optional[str] = None


class CheckoutResponse(BaseModel):
    checkout_url: str
    session_id: str


class WebhookResponse(BaseModel):
    received: bool
    result: str


# ---- admin ----

class AdminStats(BaseModel):
    users: int
    jobs_by_status: dict[str, int]
    credits_outstanding: float


class AdminUserRow(BaseModel):
    id: str
    email: str
    username: Optional[str] = None
    auth_provider: str
    is_active: bool
    is_admin: bool
    credits: float
    job_count: int
    created_at: str


class AdminUsersResponse(BaseModel):
    total: int  # all rows matching the filter
    items: list[AdminUserRow]
    next_cursor: Optional[str] = None  # null on the last page


class AdminJobRow(BaseModel):
    id: str
    user_id: Optional[str] = None
    user_email: Optional[str] = None
    job_type: str
    status: str
    input_filename: str
    progress_percentage: Optional[int] = None
    credits_reserved: float
    credits_consumed: float
    error_message: Optional[str] = None
    worker_id: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None


class AdminJobsResponse(BaseModel):
    total: int  # all rows matching the filters
    items: list[AdminJobRow]
    next_cursor: Optional[str] = None  # null on the last page


class CreditAdjustmentResponse(BaseModel):
    transaction_id: str
    balance_before: float
    balance_after: float
