"""Billing: plans, Stripe Checkout and the Stripe webhook.

Needs STRIPE_API_KEY (sk_test_... / sk_live_...) for checkout and
STRIPE_WEBHOOK_SECRET (whsec_...) for the webhook. Prices are sent inline
(price_data), so no products or prices have to be created in the Stripe
dashboard first.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..api_models import utc_z
from ..db import get_db
from ..ledger import add_credits
from ..models import Payment, PricingPlan, Subscription, User
from ..plans import CREDIT_PACKS, PAID_PLANS, PLANS, active_subscription, get_plan, get_user_plan
from ..api_models import CheckoutResponse, PlansResponse, SubscriptionOut, WebhookResponse
from ..security import get_current_user

router = APIRouter(prefix="/billing")
logger = logging.getLogger(__name__)


def _stripe():
    """The stripe module configured with the API key, or 503 when billing isn't set up."""
    settings = get_settings()
    if not settings.stripe_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "billing_not_configured",
                    "message": "Payments are not set up on the server (set STRIPE_API_KEY and STRIPE_WEBHOOK_SECRET)."},
        )
    import stripe

    stripe.api_key = settings.stripe_api_key
    return stripe


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------

@router.get("/plans", response_model=PlansResponse)
def list_plans(db: Session = Depends(get_db)):
    """Public: plans and credit packs for the Pricing page."""
    get_user_plan(db, None)  # makes sure the plan rows exist
    rows = {p.name: p for p in db.query(PricingPlan).filter(PricingPlan.is_active.is_(True)).all()}
    plans = []
    for name in PLANS:
        p = rows.get(name)
        if not p:
            continue
        plans.append({
            "id": p.name,
            "name": (p.features or {}).get("display_name", p.name.title()),
            "monthly_price": p.monthly_price,
            "annual_price": p.annual_price,
            "monthly_credits": p.monthly_credits,
            "max_image_resolution": p.max_image_resolution,
            "max_video_resolution": p.max_video_resolution,
            "concurrent_jobs": p.concurrent_jobs,
            "batch_size_limit": p.batch_size_limit,
        })
    packs = [{"id": k, **v} for k, v in CREDIT_PACKS.items()]
    return {
        "plans": plans,
        "credit_packs": packs,
        "checkout_enabled": bool(get_settings().stripe_api_key),
    }


@router.get("/subscription", response_model=SubscriptionOut)
def my_subscription(user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = get_user_plan(db, user_id)
    sub = active_subscription(db, user_id)
    return {
        "plan": plan.name,
        "status": sub.status if sub else "none",
        "billing_cycle": sub.billing_cycle if sub else None,
        "current_period_end": utc_z(sub.current_period_end) if sub else None,
    }


# ---------------------------------------------------------------------------
# Checkout
# ---------------------------------------------------------------------------

class CheckoutRequest(BaseModel):
    kind: Literal["subscription", "credits"]
    plan: Optional[str] = None  # for kind=subscription: starter | pro
    billing_cycle: Literal["monthly", "annual"] = "monthly"
    pack: Optional[str] = None  # for kind=credits: credits_100 | credits_500 | credits_1500


@router.post("/checkout", response_model=CheckoutResponse)
def create_checkout(
    body: CheckoutRequest,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe Checkout session and return its URL. The browser goes there to pay."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    settings = get_settings()
    metadata = {"user_id": str(user.id), "kind": body.kind}

    if body.kind == "subscription":
        if body.plan not in PAID_PLANS:
            raise HTTPException(status_code=400, detail={"code": "unknown_plan", "message": f"Unknown plan: {body.plan}"})
        spec = PLANS[body.plan]
        annual = body.billing_cycle == "annual"
        amount = spec["annual_price"] if annual else spec["monthly_price"]
        metadata.update({"plan": body.plan, "billing_cycle": body.billing_cycle})
        line_item = {
            "price_data": {
                "currency": "usd",
                "unit_amount": int(round(amount * 100)),
                "recurring": {"interval": "year" if annual else "month"},
                "product_data": {"name": f"{spec['display_name']} plan ({body.billing_cycle})"},
            },
            "quantity": 1,
        }
        mode = "subscription"
    else:
        pack = CREDIT_PACKS.get(body.pack or "")
        if not pack:
            raise HTTPException(status_code=400, detail={"code": "unknown_pack", "message": f"Unknown credit pack: {body.pack}"})
        metadata.update({"pack": body.pack, "credits": str(pack["credits"])})
        line_item = {
            "price_data": {
                "currency": "usd",
                "unit_amount": int(round(pack["price"] * 100)),
                "product_data": {"name": f"{pack['credits']} upscaling credits"},
            },
            "quantity": 1,
        }
        mode = "payment"

    stripe = _stripe()
    params = {
        "mode": mode,
        "line_items": [line_item],
        "success_url": f"{settings.frontend_url}/#billing=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{settings.frontend_url}/#billing=cancelled",
        "client_reference_id": str(user.id),
        "customer_email": user.email,
        "metadata": metadata,
    }
    if mode == "subscription":
        params["subscription_data"] = {"metadata": metadata}
    try:
        session = stripe.checkout.Session.create(**params)
    except Exception as e:  # stripe.StripeError and network errors
        logger.exception("Stripe checkout session failed")
        raise HTTPException(status_code=502, detail={"code": "stripe_error", "message": f"Could not start checkout: {e}"})

    logger.info("checkout session created", extra={"user_id": str(user.id), "kind": body.kind, "session_id": session["id"]})
    return {"checkout_url": session["url"], "session_id": session["id"]}


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------

def _record_payment(db: Session, user_id: UUID, external_id: str, amount_cents: int, currency: str,
                    payment_type: str, data: dict) -> Optional[Payment]:
    """Insert the payment row. Returns None if this external_id was already processed."""
    if db.query(Payment).filter(Payment.external_id == external_id).first():
        return None
    payment = Payment(
        user_id=user_id,
        amount=(amount_cents or 0) / 100.0,
        currency=(currency or "usd").upper()[:3],
        payment_type=payment_type,
        status="completed",
        external_id=external_id,
        external_data=data,
    )
    db.add(payment)
    try:
        db.flush()  # the unique index on external_id catches concurrent duplicates
    except IntegrityError:
        db.rollback()
        return None
    return payment


def _period_end(start: datetime, billing_cycle: str) -> datetime:
    return start + (timedelta(days=365) if billing_cycle == "annual" else timedelta(days=31))


def _grant_subscription(db: Session, user_id: UUID, plan_name: str, billing_cycle: str,
                        external_subscription_id: Optional[str], reference_id: str) -> None:
    plan = get_plan(db, plan_name) or get_user_plan(db, None)
    now = datetime.utcnow()
    sub = db.query(Subscription).filter(Subscription.user_id == user_id).first()
    if sub is None:
        sub = Subscription(user_id=user_id, plan_id=plan_name, billing_cycle=billing_cycle,
                           current_period_start=now, current_period_end=_period_end(now, billing_cycle))
        db.add(sub)
    else:
        sub.plan_id = plan_name
        sub.billing_cycle = billing_cycle
        sub.current_period_start = now
        sub.current_period_end = _period_end(now, billing_cycle)
    sub.status = "active"
    if external_subscription_id:
        sub.external_subscription_id = external_subscription_id

    credits = plan.monthly_credits * (12 if billing_cycle == "annual" else 1)
    if credits:
        add_credits(db, user_id, float(credits), "subscription_grant", bucket="subscription",
                    reference_id=reference_id,
                    description=f"{plan_name} plan ({billing_cycle}): {credits} credits")


def _handle_checkout_completed(db: Session, obj: dict) -> str:
    meta = obj.get("metadata") or {}
    user_id_raw = meta.get("user_id") or obj.get("client_reference_id")
    if not user_id_raw:
        return "ignored: no user"
    user_id = UUID(user_id_raw)
    if obj.get("payment_status") not in ("paid", "no_payment_required"):
        return f"ignored: payment_status={obj.get('payment_status')}"

    kind = meta.get("kind")
    payment = _record_payment(
        db, user_id, obj["id"], obj.get("amount_total") or 0, obj.get("currency"),
        "subscription" if kind == "subscription" else "credit_purchase",
        {"checkout_session": obj.get("id"), "subscription": obj.get("subscription"), "metadata": meta},
    )
    if payment is None:
        return "duplicate"

    if kind == "credits":
        credits = float(meta.get("credits") or CREDIT_PACKS.get(meta.get("pack", ""), {}).get("credits", 0))
        add_credits(db, user_id, credits, "purchase", bucket="purchased", reference_id=obj["id"],
                    description=f"Bought {int(credits)} credits")
    elif kind == "subscription":
        _grant_subscription(db, user_id, meta.get("plan", "starter"), meta.get("billing_cycle", "monthly"),
                            obj.get("subscription"), obj["id"])
    else:
        return f"ignored: kind={kind}"
    db.commit()
    return "processed"


def _handle_invoice_paid(db: Session, obj: dict) -> str:
    """Renewals: the first invoice is covered by checkout.session.completed."""
    if obj.get("billing_reason") != "subscription_cycle":
        return f"ignored: billing_reason={obj.get('billing_reason')}"
    sub = db.query(Subscription).filter(Subscription.external_subscription_id == obj.get("subscription")).first()
    if not sub:
        return "ignored: unknown subscription"
    payment = _record_payment(db, sub.user_id, obj["id"], obj.get("amount_paid") or 0, obj.get("currency"),
                              "subscription", {"invoice": obj.get("id"), "subscription": obj.get("subscription")})
    if payment is None:
        return "duplicate"
    _grant_subscription(db, sub.user_id, sub.plan_id, sub.billing_cycle, sub.external_subscription_id, obj["id"])
    db.commit()
    return "processed"


def _handle_subscription_deleted(db: Session, obj: dict) -> str:
    sub = db.query(Subscription).filter(Subscription.external_subscription_id == obj.get("id")).first()
    if not sub:
        return "ignored: unknown subscription"
    sub.status = "cancelled"
    db.commit()
    return "processed"


HANDLERS = {
    "checkout.session.completed": _handle_checkout_completed,
    "checkout.session.async_payment_succeeded": _handle_checkout_completed,
    "invoice.paid": _handle_invoice_paid,
    "customer.subscription.deleted": _handle_subscription_deleted,
}


@router.post("/webhook", response_model=WebhookResponse)
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Stripe calls this. The Stripe-Signature header is verified with
    STRIPE_WEBHOOK_SECRET before anything is processed; events are idempotent
    (payments.external_id is unique)."""
    settings = get_settings()
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=503, detail={"code": "billing_not_configured",
                                                     "message": "STRIPE_WEBHOOK_SECRET is not set"})
    payload = await request.body()
    signature = request.headers.get("stripe-signature")

    import stripe

    try:
        stripe.WebhookSignature.verify_header(payload.decode("utf-8"), signature, settings.stripe_webhook_secret, tolerance=300)
    except stripe.SignatureVerificationError:
        logger.warning("Stripe webhook with an invalid signature rejected")
        raise HTTPException(status_code=400, detail={"code": "invalid_signature", "message": "Invalid Stripe signature"})

    event = json.loads(payload)
    handler = HANDLERS.get(event.get("type"))
    if handler is None:
        return {"received": True, "result": "ignored"}
    result = handler(db, event["data"]["object"])
    logger.info("stripe webhook", extra={"event_id": event.get("id"), "event_type": event.get("type"), "result": result})
    return {"received": True, "result": result}
