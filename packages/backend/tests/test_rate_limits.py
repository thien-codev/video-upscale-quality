"""Rate limits, Retry-After and the daily guest quota (issue #24)."""

import pytest

from .conftest import make_user, png_bytes


@pytest.fixture()
def limits(monkeypatch):
    """Turn limits on for one test with small numbers; reset counters before and after."""
    from src import ratelimit
    from src.config import get_settings

    settings = get_settings()
    for name, value in {
        "rate_limit_enabled": True, "rate_limit_auth_per_minute": 3,
        "rate_limit_jobs_per_minute_ip": 100, "rate_limit_jobs_per_minute_user": 2, "guest_jobs_per_day": 2,
    }.items():
        monkeypatch.setattr(settings, name, value)
    ratelimit.reset_for_tests()
    yield settings
    ratelimit.reset_for_tests()


def _upload(client, headers=None):
    return client.post("/api/v1/jobs", headers=headers or {}, data={"scale": "2"},
                       files={"file": ("a.png", png_bytes(), "image/png")})


def test_login_burst_gets_429_with_retry_after(app_client, limits):
    make_user(app_client)
    from src import ratelimit
    ratelimit.reset_for_tests()  # the registration above counted too
    codes = []
    for _ in range(6):
        r = app_client.post("/api/v1/auth/login", json={"username": "alice", "password": "wrong-pass"})
        codes.append(r.status_code)
    assert codes[:3] == [401, 401, 401]
    assert codes[3:] == [429, 429, 429]
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["Retry-After"]) >= 1


def test_per_user_job_limit(app_client, limits, queued, db_session):
    from src.models import ProcessingJob
    headers = make_user(app_client)
    statuses = []
    for _ in range(3):
        statuses.append(_upload(app_client, headers).status_code)
        db_session.query(ProcessingJob).update({ProcessingJob.status: "completed"}, synchronize_session=False)
        db_session.commit()
    assert statuses == [200, 200, 429]


def test_guest_daily_quota(app_client, limits, queued):
    assert _upload(app_client).status_code == 200
    assert _upload(app_client).status_code == 200
    r = _upload(app_client)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert "Retry-After" in r.headers and int(r.headers["Retry-After"]) > 0


def test_guest_quota_resets_the_next_day(app_client, limits, queued, monkeypatch):
    from src import ratelimit
    assert _upload(app_client).status_code == 200
    assert _upload(app_client).status_code == 200
    assert _upload(app_client).status_code == 429
    # next UTC day: the key changes, so the quota starts again
    monkeypatch.setattr(ratelimit, "guest_quota_identity",
                        lambda request: f"{ratelimit.client_ip(request)}:2099-01-01")
    assert _upload(app_client).status_code == 200


def test_limits_can_be_disabled(app_client, limits, queued, monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    for _ in range(4):
        assert _upload(app_client).status_code == 200
