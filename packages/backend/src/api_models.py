"""Response models for routes that returned plain dicts, so /openapi.json describes every
response and a typed client can be generated (issue #25)."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class MessageResponse(BaseModel):
    message: str


class EmailMessageResponse(BaseModel):
    message: str
    email: str


class HealthResponse(BaseModel):
    status: str
    version: str


class SupportedScaleOption(BaseModel):
    scale: int
    label: str
    resolution: str


class SupportedScalesResponse(BaseModel):
    supported_scales: list[int]
    options: list[SupportedScaleOption]


class DeleteJobsResponse(BaseModel):
    deleted_count: int
    message: str


class CreditBreakdownItem(BaseModel):
    item: str
    credits: Any  # a number, or the text of the video multiplier row


class CreditEstimateResponse(BaseModel):
    credits_required: float
    breakdown: list[CreditBreakdownItem]


class WalletResponse(BaseModel):
    subscription_credits: float
    purchased_credits: float
    total_credits: float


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
