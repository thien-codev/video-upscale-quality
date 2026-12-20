"""Pricing plans, credit packs and per-user plan lookup.

Plan rows live in pricing_plans and are seeded (idempotently) from PLANS on
startup and by `python -m src.cli seed-plans`. A user's plan is their active
subscription's plan, or "free".
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from .models import PricingPlan, Subscription

FREE_PLAN = "free"

# name -> plan definition. Resolutions: hd < 1080p < 2k < 4k < 8k
PLANS: dict[str, dict] = {
    "free": {
        "display_name": "Free",
        "monthly_price": 0.0,
        "annual_price": 0.0,
        "monthly_credits": 0,
        "max_image_resolution": "2k",
        "max_video_resolution": "2k",
        "concurrent_jobs": 1,
        "batch_size_limit": 1,
        "features": {"denoising": True, "sharpening": True, "face_enhance": False, "priority": False},
    },
    "starter": {
        "display_name": "Starter",
        "monthly_price": 9.0,
        "annual_price": 90.0,
        "monthly_credits": 300,
        "max_image_resolution": "2k",
        "max_video_resolution": "4k",
        "concurrent_jobs": 2,
        "batch_size_limit": 1,
        "features": {"denoising": True, "sharpening": True, "face_enhance": False, "priority": False},
    },
    "pro": {
        "display_name": "Professional",
        "monthly_price": 29.0,
        "annual_price": 290.0,
        "monthly_credits": 1200,
        "max_image_resolution": "8k",
        "max_video_resolution": "4k",
        "concurrent_jobs": 10,
        "batch_size_limit": 10,
        "features": {"denoising": True, "sharpening": True, "face_enhance": False, "priority": True},
    },
}

# One-off credit top-ups: pack id -> (credits, price in USD)
CREDIT_PACKS: dict[str, dict] = {
    "credits_100": {"credits": 100, "price": 5.0},
    "credits_500": {"credits": 500, "price": 20.0},
    "credits_1500": {"credits": 1500, "price": 50.0},
}

PAID_PLANS = [name for name, p in PLANS.items() if p["monthly_price"] > 0]


def seed_plans(db: Session) -> int:
    """Insert or update the plan rows from PLANS. Returns how many rows changed."""
    changed = 0
    for name, spec in PLANS.items():
        row = db.query(PricingPlan).filter(PricingPlan.name == name).first()
        values = {k: v for k, v in spec.items() if k != "display_name"}
        values["features"] = {**spec["features"], "display_name": spec["display_name"]}
        if row is None:
            db.add(PricingPlan(name=name, is_active=True, **values))
            changed += 1
        else:
            for key, value in values.items():
                if getattr(row, key) != value:
                    setattr(row, key, value)
                    changed += 1
    db.commit()
    return changed


def active_subscription(db: Session, user_id) -> Optional[Subscription]:
    if not user_id:
        return None
    sub = db.query(Subscription).filter(Subscription.user_id == user_id).first()
    if sub and sub.status == "active" and sub.current_period_end > datetime.utcnow():
        return sub
    return None


def get_plan(db: Session, name: str) -> Optional[PricingPlan]:
    plan = db.query(PricingPlan).filter(PricingPlan.name == name).first()
    if plan is None and name in PLANS:  # plans not seeded yet (e.g. fresh test DB)
        seed_plans(db)
        plan = db.query(PricingPlan).filter(PricingPlan.name == name).first()
    return plan


def get_user_plan(db: Session, user_id) -> PricingPlan:
    """The PricingPlan that applies to this user (free when no active subscription)."""
    sub = active_subscription(db, user_id)
    return get_plan(db, sub.plan_id if sub else FREE_PLAN) or get_plan(db, FREE_PLAN)
