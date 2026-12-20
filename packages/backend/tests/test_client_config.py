"""Client URLs, CORS and the mobile deep link (issue #29)."""

from urllib.parse import parse_qs, urlparse

import pytest

from src.config import get_settings
from .test_auth_google import fake_id_token, google_configured, mock_token_endpoint  # noqa: F401

DEEP_LINK = "upscale://auth/callback"


def test_cors_has_no_file_origin_by_default():
    assert "file://" not in get_settings().cors_origins


def test_cors_preflight_follows_configured_origins(app_client):
    ok = app_client.options("/api/v1/auth/login", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    for origin in ("file://", "https://evil.example"):
        bad = app_client.options("/api/v1/auth/login", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in bad.headers


def test_cors_origins_come_from_the_environment(monkeypatch):
    from src.config import Settings
    monkeypatch.setenv("CORS_ORIGINS", '["https://app.example.com"]')
    monkeypatch.setenv("APP_DEEP_LINKS", '["myapp://done"]')
    s = Settings()
    assert s.cors_origins == ["https://app.example.com"]
    assert s.app_deep_links == ["myapp://done"]


def test_mobile_deep_link_receives_the_tokens(app_client, google_configured, monkeypatch):
    mock_token_endpoint(monkeypatch, fake_id_token())
    r = app_client.get("/auth/google/login", params={"app_redirect": DEEP_LINK}, follow_redirects=False)
    assert r.status_code == 302
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]

    cb = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert cb.status_code == 302
    loc = cb.headers["location"]
    assert loc.startswith(DEEP_LINK + "?"), loc
    q = parse_qs(urlparse(loc).query)
    assert q["access_token"] and q["refresh_token"] and int(q["expires_in"][0]) == 15 * 60
    me = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {q['access_token'][0]}"})
    assert me.status_code == 200 and me.json()["email"] == "gina@gmail.com"


def test_deep_link_gets_errors_too(app_client, google_configured):
    app_client.get("/auth/google/login", params={"app_redirect": DEEP_LINK}, follow_redirects=False)
    cb = app_client.get("/auth/google/callback?error=access_denied", follow_redirects=False)
    assert cb.headers["location"].startswith(DEEP_LINK + "?auth_error=")


@pytest.mark.parametrize("target", ["https://evil.example/steal", "upscale://other", "javascript:alert(1)",
                                    "upscale://auth/callback/../x"])
def test_unlisted_redirects_are_rejected(app_client, google_configured, target):
    r = app_client.get("/auth/google/login", params={"app_redirect": target}, follow_redirects=False)
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_redirect"


def test_web_flow_still_uses_the_fragment(app_client, google_configured, monkeypatch):
    mock_token_endpoint(monkeypatch, fake_id_token())
    r = app_client.get("/auth/google/login", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    cb = app_client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert cb.headers["location"].startswith("http://localhost:5173/#")
