"""Public app configuration for mobile clients (issue #25)."""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional

from ..config import get_settings
from ..credits import FACE_ENHANCE_AVAILABLE
from ..processors.local import USE_CPU_MODE

router = APIRouter(prefix="/app")


class AppFeatures(BaseModel):
    password_sign_in: bool
    google_sign_in: bool
    apple_sign_in: bool
    checkout: bool  # web checkout (Stripe) is configured
    in_app_purchases: bool
    push_notifications: bool
    face_enhance: bool
    resumable_upload: bool


class AppProcessing(BaseModel):
    upscale_mode: str  # "cpu" or "gpu"; set by the server's UPSCALE_MODE, not by clients


class AppLimits(BaseModel):
    max_file_size_mb: int
    guest_jobs_per_day: int
    file_retention_hours: int


class AppConfigResponse(BaseModel):
    api_version: str
    minimum_app_version: str  # older apps must be updated before they can be used
    latest_app_version: str
    ios_store_url: Optional[str] = None
    android_store_url: Optional[str] = None
    features: AppFeatures
    limits: AppLimits
    processing: AppProcessing


@router.get("/config", response_model=AppConfigResponse)
def app_config():
    """What the app needs at start: the minimum supported version (to force an update),
    which features this server has configured, and its limits. No sign-in required."""
    s = get_settings()
    return AppConfigResponse(
        api_version=s.app_version,
        minimum_app_version=s.minimum_app_version,
        latest_app_version=s.latest_app_version,
        ios_store_url=s.ios_store_url,
        android_store_url=s.android_store_url,
        features=AppFeatures(
            password_sign_in=True,
            google_sign_in=bool(s.google_client_id and s.google_client_secret) or bool(s.google_ios_client_id or s.google_android_client_id),
            apple_sign_in=bool(s.apple_client_ids),
            checkout=bool(s.stripe_api_key),
            in_app_purchases=bool(s.apple_iap_configured or s.google_play_package_name),
            push_notifications=bool(s.fcm_project_id or s.apns_key_id),
            face_enhance=FACE_ENHANCE_AVAILABLE,
            resumable_upload=True,
        ),
        limits=AppLimits(
            max_file_size_mb=s.max_file_size_mb,
            guest_jobs_per_day=s.guest_jobs_per_day,
            file_retention_hours=s.file_retention_hours,
        ),
        processing=AppProcessing(upscale_mode="cpu" if USE_CPU_MODE else "gpu"),
    )
