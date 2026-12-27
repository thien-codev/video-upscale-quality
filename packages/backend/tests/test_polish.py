"""Block 2 polish: credit rounding, refund bucket, login identifier, wallet lock before the limit check."""

from src.models import CreditWallet, ProcessingJob, User
from .conftest import make_user, png_bytes


def _upload(client, headers, key=None):
    h = dict(headers)
    if key:
        h["Idempotency-Key"] = key
    return client.post("/api/v1/jobs", headers=h, data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")})


def test_refund_goes_back_to_the_bucket_that_paid(app_client, db_session, queued):
    headers = make_user(app_client)
    w = db_session.query(CreditWallet).one()
    w.subscription_credits, w.purchased_credits = 0.0, 50.0
    db_session.commit()
    r = _upload(app_client, headers)
    assert r.status_code == 200, r.text
    job_id = r.json()["id"]
    db_session.expire_all()
    w = db_session.query(CreditWallet).one()
    assert w.purchased_credits < 50.0 and w.subscription_credits == 0.0
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=headers).status_code == 204
    db_session.expire_all()
    w = db_session.query(CreditWallet).one()
    assert w.purchased_credits == 50.0 and w.subscription_credits == 0.0


def test_refund_of_split_payment_restores_both_buckets(app_client, db_session, queued):
    headers = make_user(app_client)
    w = db_session.query(CreditWallet).one()
    w.subscription_credits, w.purchased_credits = 5.0, 40.0
    db_session.commit()
    job_id = _upload(app_client, headers).json()["id"]
    app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=headers)
    db_session.expire_all()
    w = db_session.query(CreditWallet).one()
    assert (w.subscription_credits, w.purchased_credits) == (5.0, 40.0)


def test_wallet_has_no_float_drift(db_session):
    from src.ledger import add_credits
    user = User(username="u", email="u@example.com", password_hash="x")
    db_session.add(user)
    db_session.commit()
    start = db_session.query(CreditWallet).filter_by(user_id=user.id).first()
    for _ in range(10):
        add_credits(db_session, user.id, 0.1, "bonus", bucket="subscription")
    db_session.commit()
    w = db_session.query(CreditWallet).filter_by(user_id=user.id).one()
    assert w.subscription_credits == 1.0 and w.total_credits == 1.0


def test_login_ignores_surrounding_spaces(app_client):
    make_user(app_client, username="spacey", password="Secret123")
    r = app_client.post("/api/v1/auth/login", json={"username": " spacey ", "password": "Secret123"})
    assert r.status_code == 200, r.text


def test_concurrent_limit_check_locks_the_wallet(app_client, db_session, queued, monkeypatch):
    from src.routes import jobs as jobs_mod
    calls = []
    real = jobs_mod.get_wallet_for_update
    monkeypatch.setattr(jobs_mod, "get_wallet_for_update", lambda db, uid: calls.append(1) or real(db, uid))
    headers = make_user(app_client)
    assert _upload(app_client, headers).status_code == 200
    assert len(calls) >= 2  # once for the limit check, once for the charge
