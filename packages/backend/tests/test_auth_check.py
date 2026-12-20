"""One auth check on every route and one 401 shape (issue #16)."""

import re
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from .conftest import make_user

SRC = Path(__file__).resolve().parents[1] / "src"
ZERO = "00000000-0000-0000-0000-000000000000"


def _auth_routes():
    """Every operation that uses the shared Bearer dependency (get_current_user or
    get_optional_user) carries the HTTPBearer security requirement in OpenAPI."""
    from src.app import app

    routes = []
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            if any("HTTPBearer" in req for req in op.get("security", [])):
                routes.append((method.upper(), path))
    return routes


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", ZERO, path)


def _expired_token(user_id):
    from src.security import create_access_token

    return create_access_token(user_id, expires_delta=timedelta(seconds=-5))


def test_no_route_parses_the_authorization_header_by_hand():
    offenders = []
    for path in (SRC / "routes").glob("*.py"):
        text = path.read_text()
        if re.search(r"headers\.get\(\s*['\"]authorization['\"]", text, re.I) or "verify_token(" in text:
            offenders.append(path.name)
    assert offenders == []


def test_auth_routes_are_found():
    routes = _auth_routes()
    paths = {p for _, p in routes}
    # spot-check that the scan sees the routes that used to parse headers by hand
    assert {"/api/v1/jobs", "/api/v1/jobs/credits/wallet", "/api/v1/jobs/credits/transactions",
            "/api/v1/auth/me", "/api/v1/jobs/{job_id}"} <= paths
    assert len(routes) >= 20


def test_expired_token_gives_401_token_expired_on_every_route(app_client, db_session):
    from src.models import User

    make_user(app_client)
    user = db_session.query(User).one()
    headers = {"Authorization": f"Bearer {_expired_token(user.id)}"}
    results = []
    for method, path in _auth_routes():
        r = app_client.request(method, _fill(path), headers=headers)
        if method == "HEAD":  # a HEAD response has no body: the status and header are all there is
            assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
            results.append((method, path, r.status_code, "(no body)"))
        else:
            code = r.json().get("error", {}).get("code")
            assert r.status_code == 401 and code == "token_expired", f"{method} {path} -> {r.status_code} {r.text[:200]}"
            results.append((method, path, r.status_code, code))
        assert r.headers.get("www-authenticate", "").startswith("Bearer")
    print("\n" + "\n".join(f"{m:6} {p:55} {s} {c}" for m, p, s, c in results))


def test_missing_token_gives_401_not_authenticated(app_client):
    for path in ("/api/v1/auth/me", "/api/v1/jobs", "/api/v1/jobs/credits/wallet"):
        r = app_client.get(path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated", path


@pytest.mark.parametrize("value", ["Bearer garbage", "Basic dXNlcjpwYXNz", "Bearer"])
def test_create_job_rejects_a_bad_authorization_header(app_client, queued, value):
    """A bad header used to turn the request into a silent guest job."""
    from .conftest import png_bytes

    r = app_client.post("/api/v1/jobs", headers={"Authorization": value}, data={"scale": "2"},
                        files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 401, r.text
    assert r.json()["error"]["code"] in ("invalid_token", "not_authenticated")
    assert queued == []


def test_expired_token_on_create_job_is_401_not_guest(app_client, db_session, queued):
    from src.models import User
    from .conftest import png_bytes

    make_user(app_client)
    user = db_session.query(User).one()
    r = app_client.post("/api/v1/jobs", headers={"Authorization": f"Bearer {_expired_token(user.id)}"},
                        data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 401 and r.json()["error"]["code"] == "token_expired"
    assert queued == []


def test_token_of_deleted_or_disabled_user_is_rejected(app_client, db_session):
    from src.models import User

    headers = make_user(app_client)
    user = db_session.query(User).one()
    user.is_active = False
    db_session.commit()
    r = app_client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


def test_token_for_unknown_user_is_invalid(app_client):
    from src.security import create_access_token

    r = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {create_access_token(uuid4())}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_token"
