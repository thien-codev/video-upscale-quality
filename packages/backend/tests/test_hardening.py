"""Pre-launch hardening: security (S1-S5), reliability (R1-R8) and output-size semantics."""

import subprocess
import uuid
from datetime import datetime, timedelta

import pytest
from starlette.requests import Request

from src.models import CreditTransaction, CreditWallet, ProcessingJob, RefreshToken, Subscription, User

from .conftest import make_user, mp4_bytes, png_bytes

JOBS = "/api/v1/jobs"
AUTH = "/api/v1/auth"


def _post(client, headers=None, name="a.png", data=None, scale=2, **extra):
    return client.post(JOBS, headers=headers or {}, data={"scale": str(scale), **extra},
                       files={"file": (name, data if data is not None else png_bytes(), "application/octet-stream")})


def _wallet(db):
    db.expire_all()
    return db.query(CreditWallet).one().total_credits


def _pro(db, username="alice", credits=1000.0):
    user = db.query(User).filter_by(username=username).one()
    db.add(Subscription(user_id=user.id, plan_id="pro", status="active", billing_cycle="monthly",
                        current_period_start=datetime.utcnow(), current_period_end=datetime.utcnow() + timedelta(days=30)))
    db.query(CreditWallet).filter_by(user_id=user.id).one().purchased_credits = credits
    db.commit()
    return user


# ---------------------------------------------------------------- S1

@pytest.mark.parametrize("secret", ["your-secret-key-change-in-production", "dev-secret-key-change-in-production",
                                    "short-but-unique", "x" * 31, "test-secret"])
def test_production_refuses_weak_jwt_secret(secret):
    from src.config import Settings
    with pytest.raises(ValueError, match="Refusing to start"):
        Settings(environment="production", jwt_secret=secret, _env_file=None)


def test_production_accepts_a_long_random_secret_and_dev_is_unchanged():
    from src.config import Settings
    assert Settings(environment="production", jwt_secret="k9" * 24, _env_file=None).environment == "production"
    assert Settings(environment="development", jwt_secret="test-secret", _env_file=None)  # dev keeps working
    with pytest.raises(ValueError):
        Settings(environment="Production", jwt_secret="k9" * 24, signed_url_secret="short", _env_file=None)


# ---------------------------------------------------------------- S2

def test_unverified_registration_cannot_become_admin_via_admin_emails(app_client, monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "admin_emails", ["alice@example.com"])
    headers = make_user(app_client)  # squatter registers the admin's address first
    assert app_client.get(f"{AUTH}/me", headers=headers).json()["is_admin"] is False
    assert app_client.get("/api/v1/admin/stats", headers=headers).status_code == 403


def test_google_sign_in_takes_over_an_unverified_squatter_account(app_client, db_session):
    from src.routes.auth import get_or_create_google_user
    squatter = make_user(app_client, "victim", "victim@example.com", "Squatter123")
    refresh = app_client.post(f"{AUTH}/login", json={"username": "victim", "password": "Squatter123"}).json()["refresh_token"]
    user = get_or_create_google_user(db_session, {"sub": "g-1", "email": "victim@example.com", "email_verified": True})
    assert user.email_verified is True and user.google_sub == "g-1" and user.password_hash is None
    assert app_client.post(f"{AUTH}/login", json={"username": "victim", "password": "Squatter123"}).status_code == 401
    assert app_client.post(f"{AUTH}/refresh", json={"refresh_token": refresh}).status_code == 401
    assert app_client.get(f"{AUTH}/me", headers=squatter).status_code == 401  # the squatter's access token died too


def test_google_link_keeps_the_password_of_a_verified_account(app_client, db_session):
    from src.routes.auth import get_or_create_google_user
    make_user(app_client, "owner", "owner@example.com", "Owner12345")
    db_session.query(User).filter_by(username="owner").update({User.email_verified: True})
    db_session.commit()
    user = get_or_create_google_user(db_session, {"sub": "g-2", "email": "owner@example.com", "email_verified": True})
    assert user.password_hash is not None
    assert app_client.post(f"{AUTH}/login", json={"username": "owner", "password": "Owner12345"}).status_code == 200


# ---------------------------------------------------------------- S3

def test_empty_and_junk_uploads_get_a_clear_400_and_are_not_charged(app_client, auth_headers, queued, db_session):
    start = _wallet(db_session)
    cases = [
        ("empty.png", b"", "empty_file"),
        ("junk.png", b"not an image at all" * 20, "invalid_image"),
        ("junk.mp4", b"\x00" * 4096, "invalid_video"),
        ("image.mp4", png_bytes(), "invalid_video"),  # a picture renamed to .mp4
        ("video.png", mp4_bytes(), "invalid_image"),  # a video renamed to .png
        ("empty.mp4", b"", "empty_file"),
    ]
    for name, data, code in cases:
        r = _post(app_client, auth_headers, name=name, data=data)
        assert r.status_code == 400, (name, r.text)
        assert r.json()["error"]["code"] == code, (name, r.text)
    assert _wallet(db_session) == start
    assert db_session.query(ProcessingJob).count() == 0 and queued == []
    assert _post(app_client, auth_headers, name="x.exe", data=b"MZ").status_code == 400  # extension allowlist stays


def test_video_without_a_video_track_is_refused(app_client, auth_headers, queued, tmp_path):
    audio = tmp_path / "a.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac", "-y", str(audio)], check=True)
    r = _post(app_client, auth_headers, name="a.mp4", data=audio.read_bytes())
    assert r.status_code == 400 and r.json()["error"]["code"] == "no_video_stream"


def test_valid_files_with_audio_and_odd_sizes_are_accepted(app_client, auth_headers, queued):
    r = _post(app_client, auth_headers, name="odd.mp4", data=mp4_bytes(426, 240, audio=True))
    assert r.status_code == 200, r.text
    assert (r.json()["config"]["output_width"], r.json()["config"]["output_height"]) == (852, 480)


# ---------------------------------------------------------------- S4

def _request(peer, xff=None):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "method": "GET", "path": "/", "headers": headers, "client": (peer, 1234),
                    "query_string": b"", "scheme": "http", "server": ("t", 80)})


def test_forwarded_for_is_ignored_without_trusted_proxies(monkeypatch):
    from src import ratelimit
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "trusted_proxies", "")
    monkeypatch.setattr(get_settings(), "trust_proxy_headers", False)
    assert ratelimit.client_ip(_request("203.0.113.9", "1.2.3.4")) == "203.0.113.9"


def test_forwarded_for_is_believed_only_from_a_trusted_proxy(monkeypatch):
    from src import ratelimit
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "trusted_proxies", "10.0.0.0/8, 172.16.0.5")
    # the proxy appends the real peer; a spoofed first hop is not believed
    assert ratelimit.client_ip(_request("10.1.1.1", "6.6.6.6, 198.51.100.7")) == "198.51.100.7"
    assert ratelimit.client_ip(_request("10.1.1.1", "198.51.100.7, 10.2.2.2")) == "198.51.100.7"
    # a direct client (not a proxy) cannot choose its own address
    assert ratelimit.client_ip(_request("203.0.113.9", "1.2.3.4")) == "203.0.113.9"
    assert ratelimit.client_ip(_request("10.1.1.1")) == "10.1.1.1"


def test_rate_limit_store_choice_and_redis_fallback(monkeypatch):
    from src import ratelimit
    from src.config import Settings
    monkeypatch.setattr(ratelimit, "get_settings", lambda: Settings(_env_file=None))
    ratelimit.reset_for_tests()
    assert isinstance(ratelimit.get_store(), ratelimit._MemoryStore)  # no REDIS_URL: memory
    monkeypatch.setattr(ratelimit, "get_settings", lambda: Settings(redis_url="redis://127.0.0.1:1/0", _env_file=None))
    ratelimit.reset_for_tests()
    store = ratelimit.get_store()
    assert isinstance(store, ratelimit._RedisStore)  # REDIS_URL set: shared
    # Redis down: still limited (in memory), never unlimited
    assert [store.hit("k", 60)[0] for _ in range(3)] == [1, 2, 3]
    ratelimit.reset_for_tests()


def test_password_reset_and_resend_have_ip_limits(app_client, monkeypatch):
    from src import ratelimit
    from src.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "rate_limit_enabled", True)
    monkeypatch.setattr(s, "rate_limit_auth_per_minute", 2)
    ratelimit.reset_for_tests()
    codes = [app_client.post(f"{AUTH}/password/forgot", json={"email": "a@example.com"}).status_code for _ in range(4)]
    ratelimit.reset_for_tests()
    assert codes == [202, 202, 429, 429]


# ---------------------------------------------------------------- S5

def test_logout_ends_the_access_token_at_once(app_client):
    r = app_client.post(f"{AUTH}/register", json={"username": "carol", "email": "carol@example.com", "password": "Secret123"})
    tokens = r.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert app_client.get(f"{AUTH}/me", headers=headers).status_code == 200
    assert app_client.post(f"{AUTH}/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    r = app_client.get(f"{AUTH}/me", headers=headers)
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_revoked"
    assert app_client.get(JOBS, headers=headers).status_code == 401


def test_logout_all_and_password_change_revoke_other_sessions(app_client):
    def login():
        r = app_client.post(f"{AUTH}/login", json={"username": "dave", "password": "Secret123"}).json()
        return {"Authorization": f"Bearer {r['access_token']}"}
    make_user(app_client, "dave")
    a, b = login(), login()
    assert app_client.post(f"{AUTH}/password/change", headers=a,
                           json={"current_password": "Secret123", "new_password": "NewSecret456"}).status_code == 204
    assert app_client.get(f"{AUTH}/me", headers=a).status_code == 200   # the device that changed it stays in
    assert app_client.get(f"{AUTH}/me", headers=b).status_code == 401   # every other sign-in ends
    assert app_client.post(f"{AUTH}/logout/all", headers=a).status_code == 204
    assert app_client.get(f"{AUTH}/me", headers=a).status_code == 401


def test_access_token_without_sid_still_works_until_it_expires(app_client, db_session):
    from src.security import create_access_token
    make_user(app_client, "erin")
    user = db_session.query(User).filter_by(username="erin").one()
    legacy = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert app_client.get(f"{AUTH}/me", headers=legacy).status_code == 200


# ---------------------------------------------------------------- R1

def test_reaper_fails_and_refunds_stuck_jobs(app_client, auth_headers, queued, db_session):
    from src.tasks import REAPED_PENDING_MESSAGE, reap_stuck_jobs
    _pro(db_session)
    start = _wallet(db_session)
    ids = [_post(app_client, auth_headers).json()["id"] for _ in range(4)]
    assert _wallet(db_session) < start
    now = datetime.utcnow()
    jobs = [db_session.get(ProcessingJob, uuid.UUID(i)) for i in ids]
    jobs[0].status, jobs[0].started_at = "processing", now - timedelta(hours=3)        # worker died
    jobs[1].status, jobs[1].started_at = "processing", now - timedelta(minutes=5)      # healthy
    jobs[2].created_at = now - timedelta(minutes=30)                                    # lost message
    jobs[3].created_at = now - timedelta(minutes=30)                                    # waiting in a long queue
    db_session.commit()

    result = reap_stuck_jobs(db_session, now=now, known_task_ids=lambda: {ids[3]})
    assert sorted(result["processing"] + result["pending"]) == sorted([ids[0], ids[2]])
    db_session.expire_all()
    statuses = [db_session.get(ProcessingJob, uuid.UUID(i)).status for i in ids]
    assert statuses == ["failed", "processing", "failed", "pending"]
    assert db_session.get(ProcessingJob, uuid.UUID(ids[2])).error_message == REAPED_PENDING_MESSAGE
    refunds = db_session.query(CreditTransaction).filter_by(transaction_type="refund").count()
    assert refunds == 2
    # running it again changes nothing and never refunds twice
    assert reap_stuck_jobs(db_session, now=now, known_task_ids=lambda: {ids[3]}) == {"processing": [], "pending": []}
    assert db_session.query(CreditTransaction).filter_by(transaction_type="refund").count() == 2


def test_reaper_does_not_guess_when_the_broker_cannot_be_inspected(app_client, auth_headers, queued, db_session):
    from src.tasks import reap_stuck_jobs
    _pro(db_session)
    young = _post(app_client, auth_headers).json()["id"]
    old = _post(app_client, auth_headers).json()["id"]
    now = datetime.utcnow()
    db_session.get(ProcessingJob, uuid.UUID(young)).created_at = now - timedelta(minutes=30)
    db_session.get(ProcessingJob, uuid.UUID(old)).created_at = now - timedelta(hours=3)
    db_session.commit()
    result = reap_stuck_jobs(db_session, now=now, known_task_ids=lambda: None)
    assert result["pending"] == [old]


def test_reaper_is_scheduled_and_tasks_are_acks_late():
    from src.celery_app import celery_app
    assert celery_app.conf.task_acks_late is True and celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.beat_schedule["reap-stuck-jobs"]["task"] == "tasks.reap_stuck_jobs"


def test_redelivered_task_takes_over_a_job_whose_worker_died(app_client, auth_headers, queued, db_session):
    from src.workers import run_job
    job_id = _post(app_client, auth_headers, data=png_bytes((40, 30))).json()["id"]
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    job.status, job.started_at, job.worker_id = "processing", datetime.utcnow(), "dead-worker"
    db_session.commit()
    assert run_job(job_id)["status"] == "skipped"  # a duplicate start must not run a live job twice
    assert run_job(job_id, redelivered=True)["status"] == "success"
    db_session.expire_all()
    assert db_session.get(ProcessingJob, uuid.UUID(job_id)).status == "completed"


# ---------------------------------------------------------------- R2

def test_batch_queue_failure_fails_and_refunds_that_file_and_all_later_ones(app_client, auth_headers, monkeypatch, db_session):
    from src.routes import jobs as jobs_routes
    _pro(db_session)
    calls = []

    class Flaky:
        def apply_async(self, args=(), **kw):
            calls.append(args[0])
            if len(calls) == 2:
                raise ConnectionError("broker down")

    monkeypatch.setattr(jobs_routes, "process_image_upscale", Flaky())
    start = _wallet(db_session)
    files = [("files", (f"p{i}.png", png_bytes(color=(i * 50, 5, 5)), "image/png")) for i in range(4)]
    r = app_client.post(f"{JOBS}/batch", headers=auth_headers, files=files, data={"scale": "2"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "queue_unavailable"
    details = r.json()["error"]["details"]
    assert len(details["queued_job_ids"]) == 1 and len(details["failed_job_ids"]) == 3
    db_session.expire_all()
    by_name = {j.input_filename: j for j in db_session.query(ProcessingJob).all()}
    assert by_name["p0.png"].status == "pending"
    assert [by_name[f"p{i}.png"].status for i in (1, 2, 3)] == ["failed"] * 3
    assert all(by_name[f"p{i}.png"].credits_consumed == 0 for i in (1, 2, 3))
    assert _wallet(db_session) == pytest.approx(start - by_name["p0.png"].credits_reserved)  # only the queued file is charged
    assert db_session.query(CreditTransaction).filter_by(transaction_type="refund").count() == 3


# ---------------------------------------------------------------- R3

def test_concurrent_duplicate_register_is_409_not_500(app_client, monkeypatch):
    from src.db import SessionLocal
    from src.routes import auth as auth_routes
    real_hash = auth_routes.hash_password

    def hash_and_let_a_rival_win(password):
        with SessionLocal() as other:  # the rival commits between our check and our insert
            other.add(User(email="race@example.com", username="racer2", auth_provider="password"))
            other.commit()
        return real_hash(password)

    monkeypatch.setattr(auth_routes, "hash_password", hash_and_let_a_rival_win)
    r = app_client.post(f"{AUTH}/register", json={"username": "racer1", "email": "race@example.com", "password": "Secret123"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_concurrent_first_google_sign_ins_share_one_account(app_client, db_session):
    from src.routes import auth as auth_routes
    claims = {"sub": "g-race", "email": "g@example.com", "email_verified": True}
    first = auth_routes.get_or_create_google_user(db_session, claims)
    loser = User(email="g@example.com", username="other", google_sub="g-race", auth_provider="google")
    again = auth_routes._insert_social_user(db_session, loser, lookup=lambda: db_session.query(User).filter_by(google_sub="g-race").first())
    assert again.id == first.id


# ---------------------------------------------------------------- R4

def test_timestamps_are_utc_with_z(app_client, auth_headers, queued):
    job = _post(app_client, auth_headers).json()
    assert job["created_at"].endswith("Z") and datetime.fromisoformat(job["created_at"].replace("Z", "+00:00")).utcoffset() == timedelta(0)
    assert app_client.get(f"{AUTH}/me", headers=auth_headers).json()["created_at"].endswith("Z")
    assert all(i["created_at"].endswith("Z") for i in app_client.get(f"{JOBS}/credits/transactions", headers=auth_headers).json()["items"])
    assert all(i["created_at"].endswith("Z") for i in app_client.get(JOBS, headers=auth_headers).json()["items"])


# ---------------------------------------------------------------- R5

def test_numeric_options_are_range_checked(app_client, auth_headers, queued):
    for field, value in (("denoise", 500), ("denoise", -1), ("sharpening", -7), ("sharpening", 101)):
        r = _post(app_client, auth_headers, **{field: value})
        assert r.status_code == 422, (field, value)
    assert _post(app_client, auth_headers, denoise=100, sharpening=100).status_code == 200
    assert app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": 1, "denoise": 101}).status_code == 422
    assert app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": -1000, "scale": 4}).status_code == 422
    assert app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": 1, "file_type": "banana"}).status_code == 422
    assert app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": 1, "scale": 7}).status_code == 400


# ---------------------------------------------------------------- R6

def test_long_unicode_filenames_are_stored_safely(app_client, auth_headers, queued, db_session):
    _pro(db_session)
    name = "видео " + "é" * 300 + ".png"
    r = _post(app_client, auth_headers, name=name)
    assert r.status_code == 200, r.text
    stored = r.json()["input_filename"]
    assert len(stored) <= 255 and stored.endswith(".png") and stored.startswith("видео")
    r = _post(app_client, auth_headers, name="../../etc/pa\x00ss\u202ewd.png")
    assert r.status_code == 200 and "/" not in r.json()["input_filename"] and "\x00" not in r.json()["input_filename"]


def test_output_and_download_names():
    from src.utils import content_disposition, output_filename
    assert output_filename("a.b.mp4", "mp4") == "a.b_upscaled.mp4"
    assert output_filename("photo.JPG", "png") == "photo_upscaled.png"
    long = output_filename("x" * 400 + ".png", "png")
    assert len(long) <= 200 and long.endswith("_upscaled.png")
    header = content_disposition("видео é.mp4")
    assert header.startswith('attachment; filename="')
    assert "filename*=UTF-8''%D0%B2%D0%B8%D0%B4%D0%B5%D0%BE%20%C3%A9.mp4" in header
    header.encode("latin-1")  # a header value must survive HTTP


def test_download_uses_the_safe_name_and_the_result_is_named_upscaled(app_client, auth_headers, queued, db_session):
    from src.workers import run_job
    job_id = _post(app_client, auth_headers, name="my.photo é.png", data=png_bytes((40, 30))).json()["id"]
    assert run_job(job_id)["status"] == "success"
    r = app_client.get(f"{JOBS}/{job_id}/download", headers=auth_headers)
    assert r.status_code == 200
    cd = r.headers["content-disposition"]
    assert "filename*=UTF-8''my.photo%20%C3%A9_upscaled.png" in cd
    assert r.headers["content-type"] == "image/png" and "filename=\"my.photo" in cd


# ---------------------------------------------------------------- R7

def test_idempotency_key_header_is_allowed_by_cors_and_honoured(app_client, auth_headers, queued, db_session):
    r = app_client.options(JOBS, headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                          "Access-Control-Request-Headers": "authorization,idempotency-key"})
    assert r.status_code == 200 and "idempotency-key" in r.headers["access-control-allow-headers"].lower()
    h = {**auth_headers, "Idempotency-Key": "click-1"}
    a, b = _post(app_client, h), _post(app_client, h)
    assert a.json()["id"] == b.json()["id"] and db_session.query(ProcessingJob).count() == 1


# ---------------------------------------------------------------- R8

def test_expired_job_shows_expired_and_download_is_410(app_client, auth_headers, queued, db_session):
    job_id = _post(app_client, auth_headers).json()["id"]
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    job.status, job.output_file_path, job.files_deleted_at = "completed", None, datetime.utcnow()
    db_session.commit()
    body = app_client.get(f"{JOBS}/{job_id}", headers=auth_headers).json()
    assert body["status"] == "expired" and body["result_available"] is False
    assert [j["status"] for j in app_client.get(JOBS, headers=auth_headers).json()["items"]] == ["expired"]
    r = app_client.get(f"{JOBS}/{job_id}/download", headers=auth_headers)
    assert r.status_code == 410 and r.json()["error"]["code"] == "output_expired"
    assert "expired" in r.json()["error"]["message"].lower() and "No output file" not in r.text
    assert app_client.get(f"{JOBS}/{job_id}/links", headers=auth_headers).status_code == 410


# ---------------------------------------------------------------- output size semantics

@pytest.mark.parametrize("w,h,scale,expected", [
    (1280, 720, 2, (2560, 1440)),
    (640, 360, 3, (1920, 1080)),
    (1920, 1080, 2, (3840, 2160)),
    (1920, 1080, 3, (3840, 2160)),        # 3x would be 5760x3240: capped, aspect kept
    (1080, 1920, 4, (2160, 3840)),        # portrait mirrors the cap
    (2560, 1440, 4, (3840, 2160)),
    (3000, 1700, 2, (3812, 2160)),
    (100, 100, 4, (400, 400)),
    (1000, 1000, 8, (2160, 2160)),        # square fits the short side of the cap
])
def test_output_is_a_true_multiple_capped_at_4k(w, h, scale, expected):
    from src.scaling import compute_output_size
    out = compute_output_size(w, h, scale)
    assert (out.width, out.height) == expected or abs(out.width - expected[0]) <= 1 and abs(out.height - expected[1]) <= 1
    assert out.width >= w and out.height >= h and out.width <= 3840 and out.height <= 3840
    assert abs(out.width / out.height - w / h) < 0.01  # aspect ratio kept


def test_video_sizes_are_even_and_never_smaller_than_the_source():
    from src.scaling import compute_output_size
    out = compute_output_size(427, 241, 2, even=True)
    assert (out.width, out.height) == (854, 482) and out.width % 2 == 0 and out.height % 2 == 0
    out = compute_output_size(3001, 1701, 2, even=True)
    assert out.width % 2 == 0 and out.height % 2 == 0 and out.width > 3001 and out.height > 1701


@pytest.mark.parametrize("w,h,scale", [(3840, 2160, 2), (2160, 3840, 2), (4000, 2000, 2), (3840, 2160, 4), (3000, 2160, 2)])
def test_source_at_the_cap_has_no_output(w, h, scale):
    from src.errors import ApiError
    from src.scaling import compute_output_size
    with pytest.raises(ApiError) as e:
        compute_output_size(w, h, scale)
    assert e.value.status_code == 400 and e.value.detail["code"] == "source_too_large_for_scale"


def test_upload_of_a_4k_source_is_refused_before_charging(app_client, auth_headers, queued, db_session):
    start = _wallet(db_session)
    r = _post(app_client, auth_headers, data=png_bytes((3840, 2160)), scale=2)
    assert r.status_code == 400 and r.json()["error"]["code"] == "source_too_large_for_scale"
    assert _wallet(db_session) == start and db_session.query(ProcessingJob).count() == 0


def test_estimate_uses_the_real_output_size_and_stays_backward_compatible(app_client):
    est = lambda **kw: app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": 10, "file_type": "video", **kw})
    plain = est(scale=3).json()
    assert plain["output_width"] is None and plain["credits_required"] > 0  # old shape, nominal scale priced
    capped = est(scale=3, source_width=1920, source_height=1080).json()
    two = est(scale=2, source_width=1920, source_height=1080).json()
    assert (capped["output_width"], capped["output_height"], capped["effective_scale"], capped["output_label"]) == (3840, 2160, 2.0, "4k")
    assert capped["credits_required"] == two["credits_required"] < plain["credits_required"]
    assert est(scale=2, source_width=3840, source_height=2160).status_code == 400
    assert est(scale=2, source_width=3840).status_code == 400
    assert sum(i["credits"] for i in capped["breakdown"]) == pytest.approx(capped["credits_required"])


def test_job_credits_match_the_estimate_for_the_real_size(app_client, auth_headers, queued, db_session):
    data = png_bytes((1920, 1080))
    job = _post(app_client, auth_headers, data=data, scale=4).json()  # 4x of 1080p: capped at 3840x2160, but free = 2K max
    assert "error" in job  # free plan: 4K is not included
    _pro(db_session)
    job = _post(app_client, auth_headers, data=data, scale=4).json()
    est = app_client.post(f"{JOBS}/credits/estimate", data={"file_size_mb": len(data) / 1024 / 1024, "scale": 4, "file_type": "image",
                                                             "source_width": 1920, "source_height": 1080}).json()
    assert job["config"]["effective_scale"] == 2.0 and job["credits_reserved"] == est["credits_required"]


def test_supported_scales_show_real_sizes(app_client):
    body = app_client.get(f"{JOBS}/supported-scales", params={"file_type": "video"}).json()
    assert body["supported_scales"] == [2, 3, 4]
    assert [o["resolution"] for o in body["options"]] == ["1920x1080", "2880x1620", "3840x2160"]
    img = app_client.get(f"{JOBS}/supported-scales", params={"file_type": "image"}).json()
    assert img["options"][0]["resolution"] == "1280x720" and img["options"][-1]["resolution"] == "3840x2160"


@pytest.mark.parametrize("w,h,ext,scale,expected", [
    (360, 640, "mp4", 3, "1080,1920"),   # portrait video, 3x
    (427, 241, "mkv", 2, "854,482"),     # odd source size, other container
])
def test_real_videos_come_out_at_the_computed_size(app_client, auth_headers, queued, db_session, w, h, ext, scale, expected):
    from src.storage import get_storage
    from src.workers import run_job
    r = _post(app_client, auth_headers, name=f"clip.{ext}", data=mp4_bytes(w, h, audio=True, ext=ext), scale=scale, output_format="mp4")
    assert r.status_code == 200, r.text
    assert run_job(r.json()["id"])["status"] == "success"
    db_session.expire_all()
    job = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    path = get_storage().local_path(job.output_file_path)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True).stdout
    assert expected in probe and "audio" in probe and path.name.endswith("_upscaled.mp4")


def test_real_image_comes_out_at_the_computed_size(app_client, auth_headers, queued, db_session):
    from PIL import Image
    from src.storage import get_storage
    from src.workers import run_job
    r = _post(app_client, auth_headers, data=png_bytes((1280, 720)), scale=2)
    assert run_job(r.json()["id"])["status"] == "success"
    db_session.expire_all()
    job = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    with Image.open(get_storage().local_path(job.output_file_path)) as im:
        assert im.size == (2560, 1440)
