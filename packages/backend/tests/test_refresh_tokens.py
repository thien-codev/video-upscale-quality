"""Refresh tokens, reuse detection and logout (issue #14)."""

from datetime import datetime, timedelta

from .conftest import make_user


def _login(client, username="alice", password="Secret123"):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def _refresh(client, token):
    return client.post("/api/v1/auth/refresh", json={"refresh_token": token})


def test_login_returns_short_access_and_refresh_token(app_client):
    make_user(app_client)
    body = _login(app_client)
    assert body["expires_in"] == 15 * 60
    assert body["refresh_token"] and body["refresh_expires_in"] == 30 * 86400
    assert body["access_token"]


def test_refresh_returns_new_pair_and_old_refresh_token_stops_working(app_client):
    make_user(app_client)
    first = _login(app_client)
    r = _refresh(app_client, first["refresh_token"])
    assert r.status_code == 200, r.text
    second = r.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"]
    assert app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"}).status_code == 200
    # the old one is now used: trying it again is reuse
    assert _refresh(app_client, first["refresh_token"]).status_code == 401


def test_reuse_of_old_refresh_token_revokes_the_whole_family(app_client):
    make_user(app_client)
    first = _login(app_client)
    second = _refresh(app_client, first["refresh_token"]).json()
    third = _refresh(app_client, second["refresh_token"]).json()

    # attacker replays the first token: family is revoked
    r = _refresh(app_client, first["refresh_token"])
    assert r.status_code == 401 and r.json()["error"]["code"] == "refresh_token_reused"

    # the legitimate newest token is dead too
    r = _refresh(app_client, third["refresh_token"])
    assert r.status_code == 401 and r.json()["error"]["code"] == "refresh_token_reused"


def test_other_login_families_are_not_affected_by_reuse(app_client):
    make_user(app_client)
    phone = _login(app_client)
    laptop = _login(app_client)
    _refresh(app_client, phone["refresh_token"])
    assert _refresh(app_client, phone["refresh_token"]).status_code == 401
    assert _refresh(app_client, laptop["refresh_token"]).status_code == 200


def test_logout_makes_refresh_fail(app_client):
    make_user(app_client)
    body = _login(app_client)
    r = app_client.post("/api/v1/auth/logout", json={"refresh_token": body["refresh_token"]})
    assert r.status_code == 204
    assert _refresh(app_client, body["refresh_token"]).status_code == 401
    # idempotent
    assert app_client.post("/api/v1/auth/logout", json={"refresh_token": body["refresh_token"]}).status_code == 204
    assert app_client.post("/api/v1/auth/logout", json={}).status_code == 204


def test_logout_revokes_tokens_rotated_from_it(app_client):
    make_user(app_client)
    first = _login(app_client)
    second = _refresh(app_client, first["refresh_token"]).json()
    app_client.post("/api/v1/auth/logout", json={"refresh_token": second["refresh_token"]})
    assert _refresh(app_client, second["refresh_token"]).status_code == 401


def test_sign_out_all_devices(app_client):
    make_user(app_client)
    phone = _login(app_client)
    laptop = _login(app_client)
    r = app_client.post("/api/v1/auth/logout/all", headers={"Authorization": f"Bearer {phone['access_token']}"})
    assert r.status_code == 204
    assert _refresh(app_client, phone["refresh_token"]).status_code == 401
    assert _refresh(app_client, laptop["refresh_token"]).status_code == 401


def test_password_change_revokes_refresh_tokens(app_client):
    headers = make_user(app_client)
    body = _login(app_client)
    r = app_client.post("/api/v1/auth/password/change", headers=headers,
                        json={"current_password": "Secret123", "new_password": "Brandnew42"})
    assert r.status_code == 204
    assert _refresh(app_client, body["refresh_token"]).status_code == 401


def test_unknown_and_expired_refresh_tokens_are_rejected(app_client, db_session):
    from src.models import RefreshToken

    make_user(app_client)
    assert _refresh(app_client, "x" * 40).status_code == 401
    body = _login(app_client)
    row = db_session.query(RefreshToken).order_by(RefreshToken.created_at.desc()).first()
    row.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db_session.commit()
    r = _refresh(app_client, body["refresh_token"])
    assert r.status_code == 401 and r.json()["error"]["code"] == "refresh_token_expired"


def test_refresh_token_is_stored_hashed(app_client, db_session):
    from src.models import RefreshToken

    make_user(app_client)
    body = _login(app_client)
    stored = [r.token_hash for r in db_session.query(RefreshToken).all()]
    assert body["refresh_token"] not in stored and all(len(h) == 64 for h in stored)


def test_access_token_alone_cannot_refresh(app_client):
    make_user(app_client)
    body = _login(app_client)
    assert _refresh(app_client, body["access_token"]).status_code == 401
