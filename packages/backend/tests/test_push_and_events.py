"""Device registration, push on job end, and live status over SSE (issue #20)."""

import json
import threading
import time
import uuid

import pytest

from .conftest import make_user, png_bytes


@pytest.fixture(autouse=True)
def push_log(monkeypatch):
    """Use the log push backend and a clean record of what it sent."""
    from src import push
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "push_backend", "log")
    push.sent_log.clear()
    return push.sent_log


def _register(client, headers, token="apns-token-aaaaaaaa", platform="ios"):
    return client.post("/api/v1/devices", headers=headers, json={"platform": platform, "token": token, "app_version": "1.2.3"})


def _job(client, headers, queued_fixture=None):
    r = client.post("/api/v1/jobs", headers=headers, data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ---- devices ----

def test_device_registration_is_idempotent(app_client, db_session):
    from src.models import Device
    headers = make_user(app_client)
    a = _register(app_client, headers)
    b = _register(app_client, headers)
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert db_session.query(Device).count() == 1
    assert "token" not in a.json()


def test_two_phones_and_listing(app_client):
    headers = make_user(app_client)
    _register(app_client, headers, "ios-token-11111111")
    _register(app_client, headers, "fcm-token-22222222", platform="android")
    assert {d["platform"] for d in app_client.get("/api/v1/devices", headers=headers).json()} == {"ios", "android"}


def test_token_moves_to_the_new_account_on_the_same_phone(app_client, db_session):
    from src.models import Device, User
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    _register(app_client, a)
    _register(app_client, b)
    dev = db_session.query(Device).one()
    assert db_session.get(User, dev.user_id).username == "bobby"
    assert app_client.get("/api/v1/devices", headers=a).json() == []


def test_unregister_and_ownership(app_client):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    dev = _register(app_client, a).json()
    assert app_client.delete(f"/api/v1/devices/{dev['id']}", headers=b).status_code == 404
    assert app_client.delete(f"/api/v1/devices/{dev['id']}", headers=a).status_code == 204
    assert app_client.get("/api/v1/devices", headers=a).json() == []


def test_registration_needs_sign_in_and_validates(app_client):
    assert app_client.post("/api/v1/devices", json={"platform": "ios", "token": "x" * 20}).status_code == 401
    headers = make_user(app_client)
    assert app_client.post("/api/v1/devices", headers=headers, json={"platform": "windows", "token": "x" * 20}).status_code == 422


def test_logout_with_device_token_stops_pushes_to_that_phone(app_client, db_session):
    from src.models import Device
    make_user(app_client)
    login = app_client.post("/api/v1/auth/login", json={"username": "alice", "password": "Secret123"}).json()
    h = {"Authorization": f"Bearer {login['access_token']}"}
    _register(app_client, h, "ios-token-11111111")
    app_client.post("/api/v1/auth/logout", json={"refresh_token": login["refresh_token"], "device_token": "ios-token-11111111"})
    assert db_session.query(Device).count() == 0


# ---- push ----

def test_push_is_sent_once_when_the_job_completes(app_client, queued, push_log):
    from src.workers import publish_job_event, run_job
    headers = make_user(app_client)
    _register(app_client, headers)
    job_id = _job(app_client, headers)
    assert run_job(job_id)["status"] == "success"
    assert len(push_log) == 1
    msg = push_log[0]
    assert msg["platform"] == "ios" and msg["data"]["job_id"] == job_id and msg["data"]["status"] == "completed"
    assert msg["data"]["deep_link"] == f"upscale://jobs/{job_id}"
    # a repeated event or a retried worker does not push again
    publish_job_event(uuid.UUID(job_id), "completed", progress=100)
    publish_job_event(uuid.UUID(job_id), "completed", progress=100)
    assert len(push_log) == 1


def test_push_on_failure_once_and_not_on_cancel(app_client, queued, push_log, db_session):
    from src.models import ProcessingJob
    from src.workers import publish_job_event
    headers = make_user(app_client)
    _register(app_client, headers)

    failed = _job(app_client, headers)
    db_session.query(ProcessingJob).filter_by(id=uuid.UUID(failed)).update({"status": "failed", "error_message": "boom"})
    db_session.commit()
    publish_job_event(uuid.UUID(failed), "failed", message="boom")
    publish_job_event(uuid.UUID(failed), "failed", message="boom")
    assert [m["data"]["status"] for m in push_log] == ["failed"]
    assert "refund" in push_log[0]["body"]

    cancelled = _job(app_client, headers)
    r = app_client.post(f"/api/v1/jobs/{cancelled}/cancel", headers=headers)
    assert r.status_code == 204
    publish_job_event(uuid.UUID(cancelled), "cancelled")
    assert len(push_log) == 1


def test_no_push_for_guest_jobs_or_users_without_devices(app_client, queued, push_log):
    from src.workers import run_job
    r = app_client.post("/api/v1/jobs", data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")})
    assert run_job(r.json()["id"])["status"] == "success"
    headers = make_user(app_client)
    assert run_job(_job(app_client, headers))["status"] == "success"
    assert push_log == []


def test_dead_tokens_are_removed(app_client, queued, db_session, monkeypatch):
    from src import push
    from src.models import Device
    from src.workers import run_job
    headers = make_user(app_client)
    _register(app_client, headers)

    def dead(device, message):
        raise push.PushError("Unregistered", token_invalid=True)
    monkeypatch.setattr(push, "transport_for", lambda device: dead)
    run_job(_job(app_client, headers))
    assert db_session.query(Device).count() == 0


def test_fcm_request_shape(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from src import push
    from src.config import get_settings
    from src.models import Device, ProcessingJob

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    sa_file = tmp_path / "sa.json"
    sa_file.write_text(json.dumps({"client_email": "svc@proj.iam.gserviceaccount.com", "private_key": pem,
                                   "token_uri": "https://oauth2.googleapis.com/token", "project_id": "proj-1"}))
    s = get_settings()
    monkeypatch.setattr(s, "fcm_service_account_file", str(sa_file))
    monkeypatch.setattr(s, "fcm_project_id", None)
    push._fcm_cache.clear()
    calls = []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.headers = code, body, {"content-type": "application/json"}
        def json(self): return self._b

    def fake_post(url, **kw):
        calls.append((url, kw))
        return R(200, {"access_token": "ya29.test", "expires_in": 3600}) if "oauth2" in url else R(200, {"name": "x"})
    monkeypatch.setattr(push.requests, "post", fake_post)

    job = ProcessingJob(id=uuid.uuid4(), user_id=uuid.uuid4(), status="completed", input_filename="a.mp4", input_file_type="video",
                        job_type="video_upscale", input_file_path="k", config={}, retention_until=None)
    push._send_fcm(Device(platform="android", token="fcm-device-token"), push.build_message(job))
    token_call, send_call = calls
    assert token_call[1]["data"]["grant_type"].endswith("jwt-bearer") and token_call[1]["data"]["assertion"].count(".") == 2
    assert send_call[0] == "https://fcm.googleapis.com/v1/projects/proj-1/messages:send"
    assert send_call[1]["headers"]["Authorization"] == "Bearer ya29.test"
    msg = send_call[1]["json"]["message"]
    assert msg["token"] == "fcm-device-token" and msg["data"]["status"] == "completed"
    assert "video" in msg["notification"]["title"]


def test_fcm_unregistered_token_is_flagged_invalid(monkeypatch):
    from src import push
    from src.models import Device

    class R:
        status_code = 404
        headers = {"content-type": "application/json"}
        def json(self): return {"error": {"status": "UNREGISTERED"}}
    monkeypatch.setattr(push, "_fcm_access_token", lambda s: ("t", "p"))
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "fcm_service_account_file", "/x")
    monkeypatch.setattr(push.requests, "post", lambda *a, **k: R())
    with pytest.raises(push.PushError) as e:
        push._send_fcm(Device(platform="android", token="t"), {"title": "a", "body": "b", "data": {}})
    assert e.value.token_invalid


def test_unconfigured_real_backend_sends_nothing(app_client, queued, monkeypatch):
    from src import push
    from src.config import get_settings
    from src.workers import run_job
    monkeypatch.setattr(get_settings(), "push_backend", "apns")
    headers = make_user(app_client)
    _register(app_client, headers)
    assert run_job(_job(app_client, headers))["status"] == "success"  # APNs not configured: logged, job unaffected


# ---- SSE ----

def _read_events(response):
    events, cur = [], {}
    for line in response.iter_lines():
        if line == "":
            if cur:
                events.append(cur)
                cur = {}
        elif line.startswith("event:"):
            cur["event"] = line[6:].strip()
        elif line.startswith("data:"):
            cur["data"] = json.loads(line[5:])
    return events


@pytest.fixture()
def fast_sse(monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "sse_poll_seconds", 0.05)


def _update(job_id, **fields):
    from src.db import SessionLocal
    from src.models import ProcessingJob
    db = SessionLocal()
    try:
        db.query(ProcessingJob).filter_by(id=uuid.UUID(job_id)).update(fields)
        db.commit()
    finally:
        db.close()


def test_sse_streams_progress_and_ends_on_completed(app_client, queued, fast_sse):
    headers = make_user(app_client)
    job_id = _job(app_client, headers)

    def worker():
        time.sleep(0.3)
        _update(job_id, status="processing", progress_percentage=10, estimated_remaining_seconds=60)
        time.sleep(0.3)
        _update(job_id, progress_percentage=55, estimated_remaining_seconds=25)
        time.sleep(0.3)
        _update(job_id, status="completed", progress_percentage=100, estimated_remaining_seconds=0, output_file_path="jobs/x/output/a.png")
    t = threading.Thread(target=worker); t.start()
    with app_client.stream("GET", f"/api/v1/jobs/{job_id}/events", headers=headers) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        events = _read_events(r)
    t.join()
    names = [e["event"] for e in events]
    assert names[-1] == "completed" and set(names[:-1]) == {"progress"}
    assert [e["data"]["progress_percentage"] for e in events] == sorted(e["data"]["progress_percentage"] for e in events)
    assert 55 in [e["data"]["progress_percentage"] for e in events]
    assert events[-1]["data"]["status"] == "completed" and events[-1]["data"]["progress_percentage"] == 100


def test_sse_ends_on_failed_with_the_error(app_client, queued, fast_sse):
    headers = make_user(app_client)
    job_id = _job(app_client, headers)
    threading.Timer(0.3, lambda: _update(job_id, status="failed", error_message="bad file")).start()
    with app_client.stream("GET", f"/api/v1/jobs/{job_id}/events", headers=headers) as r:
        events = _read_events(r)
    assert events[-1]["event"] == "failed" and events[-1]["data"]["error_message"] == "bad file"


def test_sse_of_a_finished_job_sends_the_state_and_closes(app_client, queued, fast_sse):
    headers = make_user(app_client)
    job_id = _job(app_client, headers)
    _update(job_id, status="completed", progress_percentage=100)
    with app_client.stream("GET", f"/api/v1/jobs/{job_id}/events", headers=headers) as r:
        events = _read_events(r)
    assert [e["event"] for e in events] == ["completed"]


def test_sse_is_404_for_other_users_and_works_for_guests_with_token(app_client, queued, fast_sse):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    job_id = _job(app_client, a)
    assert app_client.get(f"/api/v1/jobs/{job_id}/events", headers=b).status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}/events").status_code == 404

    g = app_client.post("/api/v1/jobs", data={"scale": "2"}, files={"file": ("a.png", png_bytes(), "image/png")}).json()
    _update(g["id"], status="cancelled")
    with app_client.stream("GET", f"/api/v1/jobs/{g['id']}/events", headers={"X-Job-Token": g["access_token"]}) as r:
        assert r.status_code == 200
        assert [e["event"] for e in _read_events(r)] == ["cancelled"]
