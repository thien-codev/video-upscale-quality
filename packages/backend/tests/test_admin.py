"""Admin endpoints and structured logs (issue #13)."""

import json
import logging

from src.models import CreditTransaction, CreditWallet, User

from .conftest import make_user

ADMIN = "/api/v1/admin"


def _promote(db, username):
    user = db.query(User).filter_by(username=username).one()
    user.is_admin = True
    db.commit()
    return user


def test_non_admin_gets_403_on_every_admin_route(app_client, auth_headers, db_session):
    target = db_session.query(User).filter_by(username="alice").one()
    routes = [
        ("get", f"{ADMIN}/stats", None),
        ("get", f"{ADMIN}/users", None),
        ("get", f"{ADMIN}/jobs", None),
        ("get", f"{ADMIN}/jobs/failed", None),
        ("post", f"{ADMIN}/users/{target.id}/credits", {"amount": 5, "reason": "test"}),
    ]
    for method, url, body in routes:
        r = getattr(app_client, method)(url, headers=auth_headers, **({"json": body} if body else {}))
        assert r.status_code == 403, (url, r.status_code)
        r = getattr(app_client, method)(url, **({"json": body} if body else {}))
        assert r.status_code in (401, 403), (url, r.status_code)  # no token at all


def test_admin_lists_users_and_jobs(app_client, db_session):
    admin_headers = make_user(app_client, "root")
    make_user(app_client, "bob")
    _promote(db_session, "root")

    r = app_client.get(f"{ADMIN}/users", headers=admin_headers)
    assert r.status_code == 200
    emails = {u["email"] for u in r.json()["items"]}
    assert {"root@example.com", "bob@example.com"} <= emails
    assert app_client.get(f"{ADMIN}/users?q=bob", headers=admin_headers).json()["total"] == 1
    assert app_client.get(f"{ADMIN}/jobs/failed", headers=admin_headers).json() == {"total": 0, "items": [], "next_cursor": None}
    assert app_client.get(f"{ADMIN}/stats", headers=admin_headers).json()["users"] == 2


def test_admin_emails_setting_grants_admin(app_client, db_session, monkeypatch):
    from src.config import get_settings

    headers = make_user(app_client, "ops")
    monkeypatch.setattr(get_settings(), "admin_emails", ["OPS@example.com"])
    # S2: the address is only trusted once its owner confirmed it
    assert app_client.get(f"{ADMIN}/stats", headers=headers).status_code == 403
    assert app_client.get("/api/v1/auth/me", headers=headers).json()["is_admin"] is False
    db_session.query(User).filter_by(username="ops").update({User.email_verified: True})
    db_session.commit()
    assert app_client.get(f"{ADMIN}/stats", headers=headers).status_code == 200
    assert app_client.get("/api/v1/auth/me", headers=headers).json()["is_admin"] is True


def test_credit_adjustment_writes_ledger_row(app_client, db_session):
    admin_headers = make_user(app_client, "root")
    make_user(app_client, "bob")
    admin = _promote(db_session, "root")
    bob = db_session.query(User).filter_by(username="bob").one()

    r = app_client.post(f"{ADMIN}/users/{bob.id}/credits", headers=admin_headers,
                        json={"amount": 25, "reason": "Compensation for failed job"})
    assert r.status_code == 200, r.text
    assert (r.json()["balance_before"], r.json()["balance_after"]) == (30.0, 55.0)

    r = app_client.post(f"{ADMIN}/users/{bob.id}/credits", headers=admin_headers, json={"amount": -40, "reason": "Chargeback"})
    assert r.json()["balance_after"] == 15.0

    db_session.expire_all()
    rows = db_session.query(CreditTransaction).filter_by(user_id=bob.id, transaction_type="admin_adjustment") \
        .order_by(CreditTransaction.created_at).all()
    assert [(t.credit_amount, t.balance_before, t.balance_after) for t in rows] == [(25.0, 30.0, 55.0), (-40.0, 55.0, 15.0)]
    assert all(t.reference_id == f"admin:{admin.id}" for t in rows)
    assert "Compensation" in rows[0].description
    assert db_session.query(CreditWallet).filter_by(user_id=bob.id).one().total_credits == 15.0

    # can't go below zero
    r = app_client.post(f"{ADMIN}/users/{bob.id}/credits", headers=admin_headers, json={"amount": -100, "reason": "too much"})
    assert r.status_code == 400


def test_json_log_format(capsys):
    from types import SimpleNamespace
    from src.logging_config import configure_logging, request_id_var

    configure_logging(SimpleNamespace(log_format="json", log_level="INFO", sentry_dsn=None, environment="test"))
    token = request_id_var.set("req-123")
    try:
        logging.getLogger("upscale.test").info("job finished", extra={"job_id": "abc", "duration_ms": 12.5})
    finally:
        request_id_var.reset(token)
    line = capsys.readouterr().out.strip().splitlines()[-1]
    data = json.loads(line)
    assert data["message"] == "job finished"
    assert data["level"] == "INFO"
    assert data["request_id"] == "req-123"
    assert data["job_id"] == "abc" and data["duration_ms"] == 12.5
    print(line)  # sample line for the PR evidence

    configure_logging(SimpleNamespace(log_format="text", log_level="INFO", sentry_dsn=None, environment="test"))
    logging.getLogger("upscale.test").info("plain")
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert "plain" in last and not last.startswith("{")


def test_requests_get_a_request_id_header(app_client):
    r = app_client.get("/health", headers={"X-Request-ID": "trace-me"})
    assert r.headers["x-request-id"] == "trace-me"
    assert app_client.get("/health").headers["x-request-id"]
