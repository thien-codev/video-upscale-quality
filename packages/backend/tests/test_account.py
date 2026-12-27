"""Password reset, email verification and change password (issue #8).
Uses the in-memory mail backend (EMAIL_BACKEND=memory) as the fake mailer."""

import re
from datetime import datetime, timedelta

import pytest

from src import mailer
from src.models import AuthToken, User

from .conftest import make_user

AUTH = "/api/v1/auth"


@pytest.fixture(autouse=True)
def clear_outbox():
    mailer.outbox.clear()
    yield
    mailer.outbox.clear()


def token_from(mail, kind):
    m = re.search(kind + r"=([A-Za-z0-9_\-]+)", mail.text)
    assert m, mail.text
    return m.group(1)


def login(client, password, user="alice"):
    return client.post(f"{AUTH}/login", json={"username": user, "password": password})


def test_mailer_backend_is_configurable(monkeypatch):
    from src.config import get_settings

    mailer.send_mail("a@example.com", "Hi", "body")
    assert mailer.outbox[-1].to == "a@example.com"
    monkeypatch.setattr(get_settings(), "email_backend", "console")
    mailer.send_mail("b@example.com", "Hi", "body")  # logs, does not raise
    assert len(mailer.outbox) == 1
    monkeypatch.setattr(get_settings(), "email_backend", "nope")
    with pytest.raises(RuntimeError):
        mailer.send_mail("c@example.com", "Hi", "body")


def test_reset_token_works_once(app_client, auth_headers):
    mailer.outbox.clear()
    r = app_client.post(f"{AUTH}/password/forgot", json={"email": "ALICE@example.com"})
    assert r.status_code == 202
    assert len(mailer.outbox) == 1 and mailer.outbox[0].subject == "Reset your password"
    token = token_from(mailer.outbox[0], "reset_token")

    r = app_client.post(f"{AUTH}/password/reset", json={"token": token, "new_password": "BrandNew42"})
    assert r.status_code == 200, r.text
    assert login(app_client, "BrandNew42").status_code == 200
    assert login(app_client, "Secret123").status_code == 401

    # second use of the same link fails
    r = app_client.post(f"{AUTH}/password/reset", json={"token": token, "new_password": "Another99"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_token"
    assert login(app_client, "BrandNew42").status_code == 200


def test_reset_token_expires(app_client, auth_headers, db_session):
    app_client.post(f"{AUTH}/password/forgot", json={"email": "alice@example.com"})
    token = token_from(mailer.outbox[-1], "reset_token")
    row = db_session.query(AuthToken).filter_by(purpose="password_reset", used_at=None).one()
    row.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db_session.commit()
    r = app_client.post(f"{AUTH}/password/reset", json={"token": token, "new_password": "BrandNew42"})
    assert r.status_code == 400
    assert login(app_client, "Secret123").status_code == 200


def test_new_reset_request_invalidates_the_old_link(app_client, auth_headers):
    app_client.post(f"{AUTH}/password/forgot", json={"email": "alice@example.com"})
    old = token_from(mailer.outbox[-1], "reset_token")
    app_client.post(f"{AUTH}/password/forgot", json={"email": "alice@example.com"})
    new = token_from(mailer.outbox[-1], "reset_token")
    assert app_client.post(f"{AUTH}/password/reset", json={"token": old, "new_password": "BrandNew42"}).status_code == 400
    assert app_client.post(f"{AUTH}/password/reset", json={"token": new, "new_password": "BrandNew42"}).status_code == 200


def test_forgot_password_does_not_reveal_accounts(app_client):
    r = app_client.post(f"{AUTH}/password/forgot", json={"email": "nobody@example.com"})
    assert r.status_code == 202
    assert mailer.outbox == []


def test_tokens_are_stored_hashed(app_client, auth_headers, db_session):
    app_client.post(f"{AUTH}/password/forgot", json={"email": "alice@example.com"})
    token = token_from(mailer.outbox[-1], "reset_token")
    hashes = [t.token_hash for t in db_session.query(AuthToken).all()]
    assert token not in hashes and all(len(h) == 64 for h in hashes)


def test_change_password_requires_the_old_password(app_client, auth_headers):
    r = app_client.post(f"{AUTH}/password/change", headers=auth_headers,
                        json={"current_password": "WrongOld1", "new_password": "BrandNew42"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "wrong_password"
    assert login(app_client, "Secret123").status_code == 200

    r = app_client.post(f"{AUTH}/password/change", headers=auth_headers,
                        json={"current_password": "Secret123", "new_password": "BrandNew42"})
    assert r.status_code == 204
    assert login(app_client, "BrandNew42").status_code == 200
    assert login(app_client, "Secret123").status_code == 401

    # weak new password and no token are rejected
    assert app_client.post(f"{AUTH}/password/change", headers=auth_headers,
                           json={"current_password": "BrandNew42", "new_password": "weak"}).status_code == 422
    assert app_client.post(f"{AUTH}/password/change",
                           json={"current_password": "BrandNew42", "new_password": "Other1234"}).status_code in (401, 403)


def test_register_sends_verification_and_link_verifies_once(app_client, db_session):
    headers = make_user(app_client, "carol")
    assert mailer.outbox[-1].to == "carol@example.com"
    assert app_client.get(f"{AUTH}/me", headers=headers).json()["email_verified"] is False
    token = token_from(mailer.outbox[-1], "verify_token")

    r = app_client.post(f"{AUTH}/email/verify", json={"token": token})
    assert r.status_code == 200
    assert app_client.get(f"{AUTH}/me", headers=headers).json()["email_verified"] is True
    assert app_client.post(f"{AUTH}/email/verify", json={"token": token}).status_code == 400

    r = app_client.post(f"{AUTH}/email/verify/resend", headers=headers)
    assert r.status_code == 202 and "already" in r.json()["message"]


def test_verifying_email_keeps_the_owners_password_and_session(app_client, db_session):
    """Verifying must not log out or lock out a normal user who registered with their own email."""
    headers = make_user(app_client, "dave")
    token = token_from(mailer.outbox[-1], "verify_token")
    assert app_client.post(f"{AUTH}/email/verify", json={"token": token}).status_code == 200
    assert app_client.get(f"{AUTH}/me", headers=headers).status_code == 200
    assert login(app_client, "Secret123", "dave").status_code == 200
