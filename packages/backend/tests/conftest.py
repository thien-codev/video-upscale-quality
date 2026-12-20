"""Shared fixtures: run the API against a throwaway SQLite database."""

import os
import tempfile

# Must be set before any src module reads settings.
_DB_DIR = tempfile.mkdtemp(prefix="upscale-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_DIR}/test.db"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.pop("GOOGLE_CLIENT_ID", None)
os.environ.pop("GOOGLE_CLIENT_SECRET", None)
os.environ["UPSCALE_MODE"] = "cpu"  # tests run the Pillow/FFmpeg scripts, never MLX
os.environ["TEMP_DIR"] = tempfile.mkdtemp(prefix="upscale-test-jobs-")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["RATE_LIMIT_ENABLED"] = "false"  # limits have their own tests (test_rate_limits.py)
os.environ["EMAIL_BACKEND"] = "memory"  # fake mailer: messages land in src.mailer.outbox

import pytest  # noqa: E402


@pytest.fixture()
def app_client():
    from fastapi.testclient import TestClient
    from src.app import app
    from src.db import Base, engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def db_session():
    from src.db import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def queued(monkeypatch):
    """Capture jobs sent to Celery instead of needing Redis. Returns the list of job ids."""
    from src.routes import jobs as jobs_routes

    sent = []

    class _Fake:
        def __init__(self, name):
            self.name = name

        def delay(self, job_id):
            sent.append(job_id)

            class _R:
                id = f"task-{job_id}"
            return _R()

        def apply_async(self, args=(), **kw):
            return self.delay(*args)

    monkeypatch.setattr(jobs_routes, "process_image_upscale", _Fake("image"))
    monkeypatch.setattr(jobs_routes, "process_video_upscale", _Fake("video"))
    monkeypatch.setattr(jobs_routes, "_revoke_task", lambda job_id: sent.append(f"revoked:{job_id}"))
    return sent


def make_user(client, username="alice", email=None, password="Secret123"):
    """Register a user and return auth headers."""
    r = client.post("/api/v1/auth/register", json={
        "username": username, "email": email or f"{username}@example.com", "password": password,
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth_headers(app_client):
    return make_user(app_client)


def png_bytes(size=(32, 24), color=(200, 30, 30)):
    import io
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()
