"""Payments and plan billing with Stripe (issue #3).

Stripe itself is not called: checkout is checked with a stubbed
stripe.checkout.Session.create, and webhooks are signed locally with the same
HMAC scheme Stripe uses, so the real signature check runs.
"""

import hashlib
import hmac
import json
import time

import pytest

from src.models import CreditTransaction, CreditWallet, Payment, PricingPlan, Subscription, User

from .conftest import make_user

WHSEC = "whsec_test_secret"
BILLING = "/api/v1/billing"


@pytest.fixture()
def stripe_config(monkeypatch):
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "stripe_api_key", "sk_test_dummy")
    monkeypatch.setattr(get_settings(), "stripe_webhook_secret", WHSEC)


@pytest.fixture()
def fake_checkout(monkeypatch):
    import stripe

    calls = []

    def create(**params):
        calls.append(params)
        return {"id": "cs_test_123", "url": "https://checkout.stripe.com/c/pay/cs_test_123"}

    monkeypatch.setattr(stripe.checkout.Session, "create", staticmethod(create))
    return calls


def sign(payload: str, secret: str = WHSEC, ts: int = None) -> str:
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def post_event(client, event: dict, secret: str = WHSEC):
    payload = json.dumps(event)
    return client.post(f"{BILLING}/webhook", content=payload,
                       headers={"Stripe-Signature": sign(payload, secret), "Content-Type": "application/json"})


def checkout_completed(user_id, kind="credits", session_id="cs_test_123", **meta):
    metadata = {"user_id": str(user_id), "kind": kind, **meta}
    return {
        "id": f"evt_{session_id}",
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": session_id, "object": "checkout.session", "payment_status": "paid",
            "amount_total": 2000, "currency": "usd", "client_reference_id": str(user_id),
            "subscription": "sub_123" if kind == "subscription" else None, "metadata": metadata,
        }},
    }


def test_plans_are_seeded_and_listed(app_client, db_session):
    r = app_client.get(f"{BILLING}/plans")
    assert r.status_code == 200
    ids = [p["id"] for p in r.json()["plans"]]
    assert ids == ["free", "starter", "pro"]
    assert {p.name for p in db_session.query(PricingPlan).all()} == {"free", "starter", "pro"}
    assert [p["id"] for p in r.json()["credit_packs"]] == ["credits_100", "credits_500", "credits_1500"]


def test_checkout_returns_stripe_url_for_logged_in_user(app_client, auth_headers, stripe_config, fake_checkout):
    r = app_client.post(f"{BILLING}/checkout", headers=auth_headers, json={"kind": "subscription", "plan": "pro"})
    assert r.status_code == 200, r.text
    assert r.json()["checkout_url"].startswith("https://checkout.stripe.com/")
    params = fake_checkout[0]
    assert params["mode"] == "subscription"
    assert params["line_items"][0]["price_data"]["unit_amount"] == 2900
    assert params["line_items"][0]["price_data"]["recurring"] == {"interval": "month"}
    assert params["metadata"]["plan"] == "pro" and params["metadata"]["kind"] == "subscription"
    assert params["customer_email"] == "alice@example.com"

    r = app_client.post(f"{BILLING}/checkout", headers=auth_headers, json={"kind": "credits", "pack": "credits_500"})
    assert r.status_code == 200
    assert fake_checkout[1]["mode"] == "payment"
    assert fake_checkout[1]["line_items"][0]["price_data"]["unit_amount"] == 2000


def test_checkout_requires_login_and_valid_plan(app_client, auth_headers, stripe_config, fake_checkout):
    assert app_client.post(f"{BILLING}/checkout", json={"kind": "credits", "pack": "credits_100"}).status_code in (401, 403)
    r = app_client.post(f"{BILLING}/checkout", headers=auth_headers, json={"kind": "subscription", "plan": "free"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "unknown_plan"


def test_checkout_without_stripe_key_returns_503(app_client, auth_headers):
    r = app_client.post(f"{BILLING}/checkout", headers=auth_headers, json={"kind": "credits", "pack": "credits_100"})
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "billing_not_configured"


def test_webhook_rejects_bad_or_missing_signature(app_client, auth_headers, stripe_config, db_session):
    user = db_session.query(User).filter_by(username="alice").one()
    event = checkout_completed(user.id, pack="credits_100", credits="100")
    assert post_event(app_client, event, secret="whsec_wrong").status_code == 400
    r = app_client.post(f"{BILLING}/webhook", content=json.dumps(event), headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    assert db_session.query(Payment).count() == 0


def test_credit_purchase_webhook_adds_credits_once(app_client, auth_headers, stripe_config, db_session):
    user = db_session.query(User).filter_by(username="alice").one()
    event = checkout_completed(user.id, kind="credits", pack="credits_500", credits="500")

    r = post_event(app_client, event)
    assert r.status_code == 200 and r.json()["result"] == "processed"
    # Stripe retries / duplicates the same event: no second credit
    r = post_event(app_client, event)
    assert r.status_code == 200 and r.json()["result"] == "duplicate"

    db_session.expire_all()
    assert db_session.query(CreditWallet).filter_by(user_id=user.id).one().total_credits == 530.0
    payments = db_session.query(Payment).filter_by(user_id=user.id).all()
    assert [(p.external_id, p.payment_type, p.amount, p.status) for p in payments] == [("cs_test_123", "credit_purchase", 20.0, "completed")]
    purchases = db_session.query(CreditTransaction).filter_by(user_id=user.id, transaction_type="purchase").all()
    assert [(t.credit_amount, t.balance_before, t.balance_after, t.reference_id) for t in purchases] == [(500.0, 30.0, 530.0, "cs_test_123")]


def test_subscription_webhook_activates_plan_and_grants_credits(app_client, auth_headers, stripe_config, db_session):
    user = db_session.query(User).filter_by(username="alice").one()
    event = checkout_completed(user.id, kind="subscription", session_id="cs_sub_1", plan="pro", billing_cycle="monthly")
    assert post_event(app_client, event).json()["result"] == "processed"
    assert post_event(app_client, event).json()["result"] == "duplicate"

    db_session.expire_all()
    sub = db_session.query(Subscription).filter_by(user_id=user.id).one()
    assert (sub.plan_id, sub.status, sub.billing_cycle, sub.external_subscription_id) == ("pro", "active", "monthly", "sub_123")
    grants = db_session.query(CreditTransaction).filter_by(user_id=user.id, transaction_type="subscription_grant").all()
    assert [g.credit_amount for g in grants] == [1200.0]
    assert app_client.get(f"{BILLING}/subscription", headers=auth_headers).json()["plan"] == "pro"

    # renewal invoice grants the next month once
    renewal = {"id": "evt_inv", "type": "invoice.paid", "data": {"object": {
        "id": "in_2", "billing_reason": "subscription_cycle", "subscription": "sub_123", "amount_paid": 2900, "currency": "usd"}}}
    assert post_event(app_client, renewal).json()["result"] == "processed"
    assert post_event(app_client, renewal).json()["result"] == "duplicate"
    db_session.expire_all()
    assert db_session.query(CreditTransaction).filter_by(user_id=user.id, transaction_type="subscription_grant").count() == 2

    cancel = {"id": "evt_del", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_123"}}}
    assert post_event(app_client, cancel).json()["result"] == "processed"
    assert app_client.get(f"{BILLING}/subscription", headers=auth_headers).json()["plan"] == "free"
