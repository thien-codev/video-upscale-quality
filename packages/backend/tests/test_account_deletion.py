"""Account deletion (issue #26)."""

from pathlib import Path

from .conftest import make_user, png_bytes


def _make_completed_job(client, headers):
    from src.workers import run_job
    r = client.post("/api/v1/jobs", headers=headers, data={"scale": "2"},
                    files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    assert run_job(r.json()["id"])["status"] == "success"
    return r.json()["id"]


def _delete(client, headers, password="Secret123"):
    return client.request("DELETE", "/api/v1/auth/me", headers=headers, json={"password": password})


def test_deleted_account_cannot_log_in_and_files_are_gone(app_client, queued, db_session):
    from src.models import (AuthToken, CreditTransaction, CreditWallet, JobEvent, ProcessingJob,
                            RefreshToken, User)
    from src.storage import get_storage

    headers = make_user(app_client)
    login = app_client.post("/api/v1/auth/login", json={"username": "alice", "password": "Secret123"}).json()
    job_id = _make_completed_job(app_client, headers)
    storage = get_storage()
    job = db_session.get(ProcessingJob, __import__("uuid").UUID(job_id))
    in_key, out_key = job.input_file_path, job.output_file_path
    assert storage.exists(in_key) and storage.exists(out_key)
    job_dir = storage.local_path(f"jobs/{job_id}/")
    assert job_dir.exists()
    db_session.expire_all()

    r = _delete(app_client, headers)
    assert r.status_code == 204, r.text

    # login fails, the old token and refresh token are dead
    assert app_client.post("/api/v1/auth/login", json={"username": "alice", "password": "Secret123"}).status_code == 401
    assert app_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert app_client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401

    # files are gone from disk, rows are gone from the database
    assert not storage.exists(in_key) and not storage.exists(out_key)
    assert not job_dir.exists()
    db_session.expire_all()
    assert db_session.query(User).count() == 0
    assert db_session.query(ProcessingJob).count() == 0
    assert db_session.query(JobEvent).count() == 0
    assert db_session.query(CreditWallet).count() == 0
    assert db_session.query(RefreshToken).count() == 0
    assert db_session.query(AuthToken).count() == 0


def test_ledger_rows_are_kept_anonymized(app_client, queued, db_session):
    from src.models import CreditTransaction

    headers = make_user(app_client)
    _make_completed_job(app_client, headers)
    before = db_session.query(CreditTransaction).count()
    assert before >= 2  # welcome grant + reserve (+ consume)
    assert _delete(app_client, headers).status_code == 204
    db_session.expire_all()
    rows = db_session.query(CreditTransaction).all()
    assert len(rows) == before
    assert all(r.user_id is None and r.job_id is None and r.description == "Account deleted" for r in rows)


def test_wrong_or_missing_password_deletes_nothing(app_client, db_session):
    from src.models import User
    headers = make_user(app_client)
    r = _delete(app_client, headers, password="Wrong1234")
    assert r.status_code == 400 and r.json()["error"]["code"] == "wrong_password"
    assert app_client.request("DELETE", "/api/v1/auth/me", headers=headers).status_code == 400
    assert db_session.query(User).count() == 1


def test_requires_sign_in(app_client):
    assert app_client.request("DELETE", "/api/v1/auth/me").status_code == 401


def test_google_account_deletes_without_a_password(app_client, db_session):
    from src.models import User
    from src.routes.auth import get_or_create_google_user
    from src.security import create_access_token

    user = get_or_create_google_user(db_session, {"sub": "g-1", "email": "g@example.com", "email_verified": True})
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    assert app_client.request("DELETE", "/api/v1/auth/me", headers=headers).status_code == 204
    db_session.expire_all()
    assert db_session.query(User).count() == 0


def test_other_users_data_is_untouched(app_client, queued, db_session):
    from src.models import ProcessingJob, User
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    job_b = _make_completed_job(app_client, b)
    assert _delete(app_client, a).status_code == 204
    db_session.expire_all()
    assert db_session.query(User).count() == 1
    assert app_client.get(f"/api/v1/jobs/{job_b}", headers=b).status_code == 200
