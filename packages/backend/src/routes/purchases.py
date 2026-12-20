"""In-app purchases of credits through Apple and Google billing (issue #27).

Digital credits bought inside an app must use the store's billing. The app sends the
store's identifier for the purchase; the server asks the store whether it is real, grants the
credits once (the store's transaction id is the unique key) and records a ledger row.
Refunds arrive as store notifications; the server re-checks the purchase with the store before
taking the credits back, so a forged notification can do nothing.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import secrets
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from jose import jwt
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..iap import StoreError, get_apple_client, get_google_client
from ..ledger import add_credits, get_wallet_for_update
from ..models import Payment
from ..ratelimit import limit_by_ip
from ..security import get_current_user
from .billing import _record_payment

router = APIRouter(prefix="/purchases")
logger = logging.getLogger(__name__)


class ProductOut(BaseModel):
    product_id: str
    credits: int


class ProductsResponse(BaseModel):
    products: list[ProductOut]


class AppleReceipt(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=64, pattern=r"^[0-9A-Za-z_-]+$",
                                description="StoreKit 2 Transaction.id of the purchase")


class GoogleReceipt(BaseModel):
    product_id: str = Field(min_length=1, max_length=200)
    purchase_token: str = Field(min_length=10, max_length=4096)


class PurchaseResponse(BaseModel):
    status: str  # "granted" | "already_granted"
    credits_granted: float  # 0 when already granted
    balance: float
    transaction_id: str


class AppleNotification(BaseModel):
    signedPayload: str = Field(min_length=10, max_length=100_000)


class NotificationResult(BaseModel):
    result: str  # refunded | ignored | already_refunded


def _credits_for(product_id: str) -> int:
    credits = get_settings().iap_credit_products.get(product_id)
    if not credits:
        raise ApiError(400, "unknown_product", f"Unknown product: {product_id}", product_id=product_id)
    return int(credits)


def _grant(db: Session, user_id: UUID, external_id: str, store: str, product_id: str, credits: int,
           amount: float, currency: str, data: dict) -> PurchaseResponse:
    """Payment row first (its unique external_id makes a replay or a race grant nothing), then credits."""
    payment = _record_payment(db, user_id, external_id, int(round(amount * 100)), currency, f"iap_{store}", data)
    if payment is None:
        existing = db.query(Payment).filter(Payment.external_id == external_id).first()
        if existing is not None and existing.user_id != user_id:
            raise ApiError(409, "purchase_belongs_to_another_account", "This purchase was already used by another account")
        wallet = get_wallet_for_update(db, user_id)
        return PurchaseResponse(status="already_granted", credits_granted=0.0, balance=wallet.total_credits,
                                transaction_id=external_id)
    add_credits(db, user_id, float(credits), "purchase", bucket="purchased", reference_id=external_id,
                description=f"Bought {credits} credits in the {'App Store' if store == 'apple' else 'Google Play'} ({product_id})")
    db.commit()
    wallet = get_wallet_for_update(db, user_id)
    logger.info("iap credits granted", extra={"store": store, "user_id": str(user_id), "credits": credits})
    return PurchaseResponse(status="granted", credits_granted=float(credits), balance=wallet.total_credits,
                            transaction_id=external_id)


def _refund(db: Session, external_id: str) -> str:
    """Take back the credits of a refunded purchase, once. The balance may go negative, which blocks
    new jobs until the account is topped up."""
    payment = db.query(Payment).filter(Payment.external_id == external_id).first()
    if payment is None:
        return "ignored"
    if payment.status == "refunded":
        return "already_refunded"
    credits = float(payment.external_data.get("credits", 0)) if payment.external_data else 0.0
    payment.status = "refunded"
    if credits and payment.user_id:
        add_credits(db, payment.user_id, -credits, "purchase_refund", bucket="purchased", reference_id=external_id,
                    description=f"Store refund: {int(credits)} credits taken back")
    db.commit()
    logger.warning("iap refund processed", extra={"external_id": external_id, "credits": credits})
    return "refunded"


@router.get("/products", response_model=ProductsResponse)
def products():
    """The store product ids that grant credits, and how many."""
    return ProductsResponse(products=[ProductOut(product_id=k, credits=v)
                                      for k, v in get_settings().iap_credit_products.items()])


@router.post("/apple", response_model=PurchaseResponse,
             dependencies=[Depends(limit_by_ip("iap", "rate_limit_auth_per_minute"))])
def apple_purchase(body: AppleReceipt, user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    """Redeem an App Store purchase: send the StoreKit transaction id."""
    s = get_settings()
    tx = get_apple_client().fetch_transaction(body.transaction_id)
    if str(tx.get("transactionId")) != body.transaction_id:
        raise ApiError(400, "invalid_receipt", "The transaction does not match")
    if tx.get("bundleId") != s.apple_iap_bundle_id:
        raise ApiError(400, "invalid_receipt", "This purchase belongs to a different app")
    if tx.get("revocationDate"):
        raise ApiError(400, "purchase_revoked", "This purchase was refunded")
    if tx.get("environment") and str(tx["environment"]).lower() != s.apple_iap_environment:
        raise ApiError(400, "invalid_receipt", "This purchase is from another store environment")
    product_id = tx.get("productId", "")
    credits = _credits_for(product_id)
    price = (tx.get("price") or 0) / 1000.0  # App Store reports milliunits
    return _grant(db, user_id, f"apple:{body.transaction_id}", "apple", product_id, credits, price,
                  tx.get("currency") or "USD", {"credits": credits, "product_id": product_id,
                                                 "original_transaction_id": tx.get("originalTransactionId")})


@router.post("/google", response_model=PurchaseResponse,
             dependencies=[Depends(limit_by_ip("iap", "rate_limit_auth_per_minute"))])
def google_purchase(body: GoogleReceipt, user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    """Redeem a Google Play purchase: send the product id and the purchase token."""
    credits = _credits_for(body.product_id)
    client = get_google_client()
    purchase = client.get_product_purchase(body.product_id, body.purchase_token)
    state = purchase.get("purchaseState")
    if state == 2:
        raise ApiError(409, "purchase_pending", "The payment is still pending. Credits arrive when it completes.")
    if state != 0:
        raise ApiError(400, "purchase_not_completed", "This purchase was canceled or refunded")
    order_id = purchase.get("orderId")
    if not order_id:
        raise ApiError(400, "invalid_receipt", "Google Play returned no order id")
    response = _grant(db, user_id, f"google:{order_id}", "google", body.product_id, credits, 0.0, "USD",
                      {"credits": credits, "product_id": body.product_id, "purchase_token_prefix": body.purchase_token[:12]})
    if response.status == "granted":
        try:
            client.consume(body.product_id, body.purchase_token)  # lets the user buy the same product again
        except Exception:
            logger.exception("could not consume the Google Play purchase %s", order_id)
    return response


@router.post("/apple/notifications", response_model=NotificationResult,
             dependencies=[Depends(limit_by_ip("iap-notify", "rate_limit_auth_per_minute"))])
def apple_notification(body: AppleNotification, db: Session = Depends(get_db)):
    """App Store Server Notifications V2 endpoint (set it in App Store Connect). The payload is only
    used to find the transaction; whether it was refunded is read from the App Store itself."""
    try:
        payload = jwt.get_unverified_claims(body.signedPayload)
        signed_tx = (payload.get("data") or {}).get("signedTransactionInfo")
        tx_id = str(jwt.get_unverified_claims(signed_tx).get("transactionId")) if signed_tx else None
    except Exception:
        raise ApiError(400, "invalid_notification", "Could not read the notification")
    if not tx_id or payload.get("notificationType") not in ("REFUND", "REVOKE"):
        return NotificationResult(result="ignored")
    if not db.query(Payment).filter(Payment.external_id == f"apple:{tx_id}").first():
        return NotificationResult(result="ignored")
    tx = get_apple_client().fetch_transaction(tx_id)  # authoritative: forged payloads cannot refund anyone
    if not tx.get("revocationDate"):
        return NotificationResult(result="ignored")
    return NotificationResult(result=_refund(db, f"apple:{tx_id}"))


@router.post("/google/notifications", response_model=NotificationResult,
             dependencies=[Depends(limit_by_ip("iap-notify", "rate_limit_auth_per_minute"))])
def google_notification(body: dict, secret: Optional[str] = Query(None), db: Session = Depends(get_db)):
    """Google Play real-time developer notifications (Pub/Sub push to this URL with ?secret=...). A voided
    purchase is re-checked with Google Play before credits are taken back."""
    expected = get_settings().google_play_notification_secret
    if not expected or not secret or not secrets.compare_digest(secret, expected):
        raise ApiError(403, "invalid_secret", "Invalid notification secret")
    try:
        data = json.loads(base64.b64decode(body["message"]["data"]))
    except (KeyError, ValueError, binascii.Error, TypeError):
        raise ApiError(400, "invalid_notification", "Could not read the notification")
    voided = data.get("voidedPurchaseNotification")
    if not voided:
        return NotificationResult(result="ignored")
    token, order_id = voided.get("purchaseToken"), voided.get("orderId")
    external_id = f"google:{order_id}"
    payment = db.query(Payment).filter(Payment.external_id == external_id).first()
    if payment is None or not token:
        return NotificationResult(result="ignored")
    product_id = (payment.external_data or {}).get("product_id", "")
    purchase = get_google_client().get_product_purchase(product_id, token)
    if purchase.get("purchaseState") == 0:
        return NotificationResult(result="ignored")  # still valid: not voided after all
    return NotificationResult(result=_refund(db, external_id))
