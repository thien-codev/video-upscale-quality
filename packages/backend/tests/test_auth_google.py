"""Google sign-in (OAuth code flow). Google's token endpoint is mocked."""

import time
from urllib.parse import parse_qs, urlparse

import pytest
from jose import jwt

from src.config import get_settings
from src.models import User, CreditWallet
from src.routes import auth as auth_routes

CLIENT_ID = "test-client-id.apps.googleusercontent.com"


@pytest.fixture()
def google_configured(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(settings, "google_client_secret", "test-secret")
    return settings


def fake_id_token(sub="1234567890", email="gina@gmail.com", **extra):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": sub,
        "email": email,
        "email_verified": True,
        "exp": int(time.time()) + 600,
        "iat": int(time.time()),
        **extra,
    }
    return jwt.encode(claims, "irrelevant", algorithm="HS256")


class FakeResp:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def mock_token_endpoint(monkeypatch, id_token, status_code=200, calls=None):
    def fake_post(url, data=None, timeout=None):
        assert url == auth_routes.GOOGLE_TOKEN_URL
        assert data["client_secret"] == "test-secret"
        assert data["redirect_uri"] == "http://localhost:5001/auth/google/callback"
        if calls is not None:
            calls.append(data)
        return FakeResp(status_code, {"id_token": id_token, "access_token": "x"})

    monkeypatch.setattr(auth_routes.requests, "post", fake_post)


def start_login(client):
    r = client.get("/auth/google/login", follow_redirects=False)
    assert r.status_code == 302
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    return r, state


def fragment(resp):
    loc = resp.headers["location"]
    assert loc.startswith("http://localhost:5173/#")
    return parse_qs(urlparse(loc).fragment)


def test_not_configured_returns_503(app_client):
    assert app_client.get("/api/v1/auth/config").json() == {"password": True, "google": False}
    assert app_client.get("/auth/google/login", follow_redirects=False).status_code == 503


def test_login_redirects_to_google_with_state_cookie(app_client, google_configured):
    assert app_client.get("/api/v1/auth/config").json()["google"] is True
    r, state = start_login(app_client)
    url = urlparse(r.headers["location"])
    q = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    assert q["client_id"] == [CLIENT_ID]
    assert q["redirect_uri"] == ["http://localhost:5001/auth/google/callback"]
    assert q["scope"] == ["openid email profile"]
    assert q["response_type"] == ["code"]
    assert app_client.cookies.get(auth_routes.OAUTH_STATE_COOKIE) == state
    # The client secret must never reach the browser
    assert "test-secret" not in r.headers["location"]


def test_callback_creates_user_with_sub_email_and_credits(app_client, google_configured, monkeypatch, db_session):
    mock_token_endpoint(monkeypatch, fake_id_token())
    _, state = start_login(app_client)
    r = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert r.status_code == 302
    token = fragment(r)["access_token"][0]

    user = db_session.query(User).filter_by(google_sub="1234567890").one()
    assert user.email == "gina@gmail.com"
    assert user.auth_provider == "google"
    assert user.password_hash is None
    assert db_session.query(CreditWallet).filter_by(user_id=user.id).one().total_credits == 30.0

    me = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "gina@gmail.com"


def test_returning_google_user_reuses_account(app_client, google_configured, monkeypatch, db_session):
    mock_token_endpoint(monkeypatch, fake_id_token())
    for _ in range(2):
        _, state = start_login(app_client)
        r = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
        assert "access_token" in fragment(r)
    assert db_session.query(User).filter_by(google_sub="1234567890").count() == 1
    assert db_session.query(CreditWallet).count() == 1


def test_google_links_existing_password_account_by_verified_email(app_client, google_configured, monkeypatch, db_session):
    app_client.post("/api/v1/auth/register", json={"username": "gina", "email": "gina@gmail.com", "password": "Secret123"})
    mock_token_endpoint(monkeypatch, fake_id_token())
    _, state = start_login(app_client)
    r = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert "access_token" in fragment(r)
    assert db_session.query(User).count() == 1
    assert db_session.query(User).one().google_sub == "1234567890"


def test_bad_state_is_rejected(app_client, google_configured, monkeypatch, db_session):
    calls = []
    mock_token_endpoint(monkeypatch, fake_id_token(), calls=calls)
    start_login(app_client)
    r = app_client.get("/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert "invalid state" in fragment(r)["auth_error"][0]
    assert calls == []  # never exchanged the code
    assert db_session.query(User).count() == 0


@pytest.mark.parametrize("bad", [
    {"aud": "someone-else"},
    {"iss": "https://evil.example.com"},
    {"exp": int(time.time()) - 10},
])
def test_invalid_id_token_is_rejected(app_client, google_configured, monkeypatch, db_session, bad):
    mock_token_endpoint(monkeypatch, fake_id_token(**bad))
    _, state = start_login(app_client)
    r = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert "auth_error" in fragment(r)
    assert db_session.query(User).count() == 0


def test_user_cancelled_on_google(app_client, google_configured):
    r = app_client.get("/auth/google/callback?error=access_denied", follow_redirects=False)
    assert "cancelled" in fragment(r)["auth_error"][0]
