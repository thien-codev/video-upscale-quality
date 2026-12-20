"""Job ownership on status, output and actions (issue #17) and guest download tokens (issue #18),
plus the /auth/me wallet and avatar fields (issue #30)."""

import re

from .conftest import make_user, png_bytes


def _create(client, headers=None, name="a.png"):
    return client.post("/api/v1/jobs", headers=headers or {}, data={"scale": "2"},
                       files={"file": (name, png_bytes(), "image/png")})


def _run(job_id):
    from src.workers import run_job
    assert run_job(job_id)["status"] == "success"


def test_user_b_gets_404_for_user_a_job_on_every_route(app_client, queued):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    job_id = _create(app_client, a).json()["id"]
    _run(job_id)
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers=b).status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}/download", headers=b).status_code == 404
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=b).status_code == 404
    assert app_client.delete(f"/api/v1/jobs/{job_id}", headers=b).status_code == 404
    # no header at all is a 404 for an account job too, not a leak
    assert app_client.get(f"/api/v1/jobs/{job_id}").status_code == 404
    # owner still sees it
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers=a).status_code == 200


def test_unknown_job_is_404(app_client):
    assert app_client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000").status_code == 404


def test_status_has_no_server_file_paths(app_client, auth_headers, queued):
    job_id = _create(app_client, auth_headers).json()["id"]
    _run(job_id)
    body = app_client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers).json()
    assert "output_file_path" not in body and "input_file_path" not in body
    assert body["output_filename"].endswith(".png") and body["result_available"] is True
    assert "/" not in body["output_filename"]
    listing = app_client.get("/api/v1/jobs", headers=auth_headers).json()
    assert all("file_path" not in j for j in listing)


def test_guest_job_needs_its_token(app_client, queued):
    r = _create(app_client)
    assert r.status_code == 200, r.text
    job_id, token = r.json()["id"], r.json()["access_token"]
    assert re.fullmatch(r"[A-Za-z0-9_\-]{43}", token)  # 32 random bytes = 256 bits
    _run(job_id)

    assert app_client.get(f"/api/v1/jobs/{job_id}").status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}/download").status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers={"X-Job-Token": "wrong"}).status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}/download", headers={"X-Job-Token": "wrong"}).status_code == 404

    ok = {"X-Job-Token": token}
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers=ok).status_code == 200
    d = app_client.get(f"/api/v1/jobs/{job_id}/download", headers=ok)
    assert d.status_code == 200 and d.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_guest_token_is_not_stored_and_not_returned_later(app_client, queued, db_session):
    from src.models import ProcessingJob
    r = _create(app_client)
    job_id, token = r.json()["id"], r.json()["access_token"]
    job = db_session.get(ProcessingJob, __import__("uuid").UUID(job_id))
    assert token not in (job.access_token_hash or "")
    assert job.access_token_hash and len(job.access_token_hash) == 64
    assert "access_token" not in app_client.get(f"/api/v1/jobs/{job_id}", headers={"X-Job-Token": token}).json()


def test_account_job_ignores_guest_token(app_client, queued):
    a = make_user(app_client, "alice")
    job_id = _create(app_client, a).json()["id"]
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers={"X-Job-Token": "anything"}).status_code == 404


def test_guest_can_cancel_only_with_token(app_client, queued):
    r = _create(app_client)
    job_id, token = r.json()["id"], r.json()["access_token"]
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 404
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers={"X-Job-Token": token}).status_code == 204


def test_auth_me_returns_wallet_and_avatar(app_client, auth_headers):
    body = app_client.get("/api/v1/auth/me", headers=auth_headers).json()
    assert body["total_credits"] == 30.0
    assert body["subscription_credits"] + body["purchased_credits"] == body["total_credits"]
    assert "profile_picture_url" in body and body["profile_picture_url"] is None
