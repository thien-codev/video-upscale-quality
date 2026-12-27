"""Batch upload: several files per request, one job per file (issue #5)."""

from datetime import datetime, timedelta

from src.models import CreditTransaction, CreditWallet, ProcessingJob, Subscription, User

from .conftest import mp4_bytes, png_bytes

BATCH = "/api/v1/jobs/batch"


def files(n, ext="png", mime="image/png"):
    return [("files", (f"photo{i}.{ext}", png_bytes(color=(i * 40 % 255, 10, 10)), mime)) for i in range(n)]


def _stored_files():
    from pathlib import Path
    from src.config import get_settings
    root = Path(get_settings().temp_dir) / "jobs"
    return sorted(str(p) for p in root.rglob("*") if p.is_file()) if root.exists() else []


def make_pro(db, username="alice"):
    user = db.query(User).filter_by(username=username).one()
    db.add(Subscription(user_id=user.id, plan_id="pro", status="active", billing_cycle="monthly",
                        current_period_start=datetime.utcnow(), current_period_end=datetime.utcnow() + timedelta(days=30)))
    db.query(CreditWallet).filter_by(user_id=user.id).one().purchased_credits = 500.0
    db.commit()
    return user


def test_batch_returns_one_job_per_file(app_client, auth_headers, queued, db_session):
    user = make_pro(db_session)
    r = app_client.post(BATCH, headers=auth_headers, files=files(3), data={"scale": "4", "output_format": "png"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["count"] == 3
    assert sorted(j["input_filename"] for j in body["jobs"]) == ["photo0.png", "photo1.png", "photo2.png"]
    assert len({j["id"] for j in body["jobs"]}) == 3
    assert sorted(queued) == sorted(j["id"] for j in body["jobs"])
    # each job reserved its own credits
    reserves = db_session.query(CreditTransaction).filter_by(user_id=user.id, transaction_type="reserve").count()
    assert reserves == 3


def test_free_plan_is_limited_to_one_file_by_the_server(app_client, auth_headers, queued, db_session):
    r = app_client.post(BATCH, headers=auth_headers, files=files(2), data={"scale": "2"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "plan_batch_limit"
    assert r.json()["error"]["details"]["limit"] == 1
    assert db_session.query(ProcessingJob).count() == 0 and queued == []

    r = app_client.post(BATCH, headers=auth_headers, files=files(1), data={"scale": "2"})
    assert r.status_code == 200 and r.json()["count"] == 1


def test_anonymous_batch_of_more_than_one_needs_login(app_client, queued):
    r = app_client.post(BATCH, files=files(2), data={"scale": "2"})
    assert r.status_code == 401


def test_pro_batch_above_limit_is_rejected(app_client, auth_headers, queued, db_session):
    make_pro(db_session)
    r = app_client.post(BATCH, headers=auth_headers, files=files(11), data={"scale": "2"})
    assert r.status_code == 403 and r.json()["error"]["details"]["limit"] == 10


def test_batch_is_all_or_nothing_when_credits_run_out(app_client, auth_headers, queued, db_session):
    user = make_pro(db_session)
    wallet = db_session.query(CreditWallet).filter_by(user_id=user.id).one()
    wallet.purchased_credits = 0.0
    wallet.subscription_credits = 30.0  # enough for one 2x image (~14 credits), not three
    db_session.commit()
    files_before = _stored_files()
    r = app_client.post(BATCH, headers=auth_headers, files=files(3), data={"scale": "2"})
    assert r.status_code == 402
    db_session.expire_all()
    assert db_session.query(ProcessingJob).count() == 0
    assert db_session.query(CreditWallet).filter_by(user_id=user.id).one().total_credits == 30.0
    assert queued == []
    # no uploads are left behind in storage, including the file that hit the limit
    assert _stored_files() == files_before


def test_batch_rejects_unsupported_file(app_client, auth_headers, queued, db_session):
    make_pro(db_session)
    bad = files(1) + [("files", ("notes.txt", b"hello", "text/plain"))]
    r = app_client.post(BATCH, headers=auth_headers, files=bad, data={"scale": "2"})
    assert r.status_code == 400
    assert db_session.query(ProcessingJob).count() == 0


def test_video_never_gets_an_image_output_format(app_client, queued, db_session):
    """The upload form defaults output_format to png; a video job must still write a video
    (a .png target made ffmpeg fail with 'Cannot write more than one file')."""
    r = app_client.post("/api/v1/jobs", files=[("file", ("clip.mp4", mp4_bytes(), "video/mp4"))],
                        data={"scale": "2", "output_format": "png"})
    assert r.status_code == 200, r.text
    job = db_session.query(ProcessingJob).filter_by(input_filename="clip.mp4").one()
    assert job.config["output_format"] == "mp4"

    from src.workers import _output_format
    legacy = ProcessingJob(job_type="video_upscale", input_filename="old.mov", config={"output_format": "png"})
    assert _output_format(legacy) == "mov"
    image = ProcessingJob(job_type="image_upscale", input_filename="a.jpg", config={"output_format": "mp4"})
    assert _output_format(image) == "jpg"
