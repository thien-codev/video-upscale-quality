"""Every error uses {"error": {"code", "message", "details"}} (issue #23)."""

from .conftest import make_user, png_bytes


def _assert_shape(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"}, body
    assert set(body["error"]) == {"code", "message", "details"}, body
    assert body["error"]["code"] == code, body
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    return body["error"]


def test_400_bad_request(app_client):
    _assert_shape(app_client.post("/api/v1/jobs", files={"file": ("a.txt", b"x", "text/plain")}), 400, "unsupported_format")


def test_401_missing_and_bad_credentials(app_client):
    _assert_shape(app_client.get("/api/v1/auth/me"), 401, "not_authenticated")
    _assert_shape(app_client.post("/api/v1/auth/login", json={"username": "nobody", "password": "x"}), 401, "invalid_credentials")


def test_402_insufficient_credits(app_client, db_session, queued):
    from src.models import CreditWallet

    headers = make_user(app_client)
    w = db_session.query(CreditWallet).one()
    w.subscription_credits = 0
    db_session.commit()
    err = _assert_shape(app_client.post("/api/v1/jobs", headers=headers, data={"scale": "2"},
                                        files={"file": ("a.png", png_bytes(), "image/png")}), 402, "insufficient_credits")
    assert err["details"]["available"] == 0 and err["details"]["required"] > 0


def test_403_forbidden(app_client):
    headers = make_user(app_client)
    _assert_shape(app_client.get("/api/v1/admin/stats", headers=headers), 403, "forbidden")


def test_404_not_found(app_client):
    headers = make_user(app_client)
    _assert_shape(app_client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000", headers=headers), 404, "not_found")
    _assert_shape(app_client.get("/api/v1/no-such-route"), 404, "not_found")


def test_409_conflict(app_client):
    make_user(app_client)
    _assert_shape(app_client.post("/api/v1/auth/register", json={
        "username": "alice", "email": "other@example.com", "password": "Secret123"}), 409, "username_taken")


def test_422_validation_error_lists_fields(app_client):
    err = _assert_shape(app_client.post("/api/v1/auth/register", json={"username": "x"}), 422, "validation_error")
    fields = err["details"]["fields"]
    assert isinstance(fields, list) and fields
    assert {"loc", "msg", "type"} <= set(fields[0])


def test_500_unhandled_error_is_wrapped(app_client, monkeypatch):
    from fastapi.testclient import TestClient
    from src.app import app
    from src.routes import auth

    monkeypatch.setattr(auth, "get_settings", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    with TestClient(app, raise_server_exceptions=False) as client:
        r = client.get("/api/v1/auth/config")
    err = _assert_shape(r, 500, "internal_error")
    assert "boom" not in err["message"]
