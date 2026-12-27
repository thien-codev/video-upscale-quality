"""Plan limits on job creation: max resolution and concurrent jobs (issue #7)."""

from datetime import datetime, timedelta

import pytest

from src.models import CreditWallet, ProcessingJob, Subscription, User

from .conftest import make_user, mp4_bytes, png_bytes

JOBS = "/api/v1/jobs"


def upload(client, headers=None, name="a.png", scale=2, mime="image/png", data=None):
    return client.post(JOBS, headers=headers or {}, files={"file": (name, data or png_bytes(), mime)},
                       data={"scale": str(scale), "output_format": "png"})


def subscribe(db, username, plan):
    user = db.query(User).filter_by(username=username).one()
    db.add(Subscription(user_id=user.id, plan_id=plan, status="active", billing_cycle="monthly",
                        current_period_start=datetime.utcnow(), current_period_end=datetime.utcnow() + timedelta(days=30)))
    wallet = db.query(CreditWallet).filter_by(user_id=user.id).one()
    wallet.purchased_credits = 1000.0
    db.commit()
    return user


def test_anonymous_gets_401_with_code_above_free_tier(app_client, queued):
    r = upload(app_client, scale=4)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "login_required"
    # 2K video (scale 3) is no longer a way around the login check
    r = upload(app_client, name="v.mp4", mime="video/mp4", scale=3, data=mp4_bytes())
    assert r.status_code == 401
    assert upload(app_client, scale=2).status_code == 200


def test_free_user_gets_403_for_4k_video_and_8k_image(app_client, auth_headers, queued):
    r = upload(app_client, auth_headers, name="clip.mp4", mime="video/mp4", scale=4, data=mp4_bytes(960, 540))
    assert r.status_code == 403, r.text
    err = r.json()["error"]
    assert err["code"] == "plan_resolution_limit"
    detail = err["details"]
    assert (detail["plan"], detail["requested"], detail["max_allowed"]) == ("free", "4k", "2k")

    # 8x of 640x360 would be 5120x2880: capped to 4K, which the free plan does not include
    r = upload(app_client, auth_headers, scale=8, data=png_bytes((640, 360)))
    assert r.status_code == 403 and r.json()["error"]["details"]["requested"] == "4k"
    assert queued == []  # nothing was queued or charged


def test_plan_limit_follows_the_real_output_size_not_the_scale_name(app_client, auth_headers, queued):
    # a small clip at 4x stays under 2K, so the free plan may make it
    r = upload(app_client, auth_headers, name="small.mp4", mime="video/mp4", scale=4, data=mp4_bytes(64, 48))
    assert r.status_code == 200, r.text
    assert (r.json()["config"]["output_width"], r.json()["config"]["output_height"]) == (256, 192)


def test_paid_plan_allows_4k(app_client, auth_headers, queued, db_session):
    subscribe(db_session, "alice", "starter")
    r = upload(app_client, auth_headers, name="clip.mp4", mime="video/mp4", scale=4, data=mp4_bytes(960, 540))
    assert r.status_code == 200, r.text
    assert (r.json()["config"]["output_width"], r.json()["config"]["output_height"]) == (3840, 2160)


def test_expired_subscription_falls_back_to_free(app_client, auth_headers, queued, db_session):
    user = subscribe(db_session, "alice", "pro")
    sub = db_session.query(Subscription).filter_by(user_id=user.id).one()
    sub.current_period_end = datetime.utcnow() - timedelta(days=1)
    db_session.commit()
    assert upload(app_client, auth_headers, scale=8, data=png_bytes((640, 360))).status_code == 403


def test_concurrent_job_limit_returns_429_with_code(app_client, auth_headers, queued, db_session):
    assert upload(app_client, auth_headers).status_code == 200  # free plan: 1 active job
    r = upload(app_client, auth_headers)
    assert r.status_code == 429
    err = r.json()["error"]
    detail = err["details"]
    assert err["code"] == "concurrent_job_limit" and detail["limit"] == 1 and detail["active"] == 1

    # when the first job finishes, the user can start another
    db_session.query(ProcessingJob).update({ProcessingJob.status: "completed"})
    db_session.commit()
    assert upload(app_client, auth_headers).status_code == 200


def test_pro_plan_concurrency_and_global_ceiling(app_client, auth_headers, queued, db_session, monkeypatch):
    from src.config import get_settings

    subscribe(db_session, "alice", "pro")
    monkeypatch.setattr(get_settings(), "max_concurrent_jobs", 3)
    for _ in range(3):
        assert upload(app_client, auth_headers).status_code == 200
    r = upload(app_client, auth_headers)
    assert r.status_code == 429 and r.json()["error"]["details"]["limit"] == 3


def test_insufficient_credits_is_402_not_500(app_client, auth_headers, queued, db_session):
    wallet = db_session.query(CreditWallet).one()
    wallet.subscription_credits = 1.0
    db_session.commit()
    r = upload(app_client, auth_headers)
    assert r.status_code == 402
    assert r.json()["error"]["code"] == "insufficient_credits"
    assert db_session.query(ProcessingJob).count() == 0
