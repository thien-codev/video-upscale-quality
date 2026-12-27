"""Open bugs C/N (#36-#44) and admin cursor pagination (#22)."""

import uuid
from datetime import datetime, timedelta

from src.models import CreditTransaction, CreditWallet, ProcessingJob, User

from .conftest import make_user, mp4_bytes, png_bytes

JOBS = "/api/v1/jobs"


def _post(client, headers, name="a.png", scale=2, data=None):
    return client.post(JOBS, headers=headers, files={"file": (name, data or png_bytes(), "image/png")},
                       data={"scale": str(scale), "output_format": "png"})


# --- N4 (#39): delete of an unfinished job refunds once -----------------------------------------

def test_delete_pending_job_refunds_once(app_client, auth_headers, queued, db_session):
    before = db_session.query(CreditWallet).one().total_credits
    job_id = _post(app_client, auth_headers).json()["id"]
    db_session.expire_all()
    assert db_session.query(CreditWallet).one().total_credits < before  # reserved

    assert app_client.delete(f"{JOBS}/{job_id}", headers=auth_headers).status_code == 204
    db_session.expire_all()
    assert db_session.query(CreditWallet).one().total_credits == before
    refunds = db_session.query(CreditTransaction).filter_by(transaction_type="refund").all()
    assert len(refunds) == 1
    assert f"revoked:{job_id}" in queued

    # deleting again: the job is gone, nothing more is refunded
    assert app_client.delete(f"{JOBS}/{job_id}", headers=auth_headers).status_code == 404
    db_session.expire_all()
    assert db_session.query(CreditWallet).one().total_credits == before


def test_delete_completed_job_does_not_refund(app_client, auth_headers, queued, db_session):
    job_id = _post(app_client, auth_headers).json()["id"]
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    job.status = "completed"
    db_session.commit()
    after_reserve = db_session.query(CreditWallet).one().total_credits
    assert app_client.delete(f"{JOBS}/{job_id}", headers=auth_headers).status_code == 204
    db_session.expire_all()
    assert db_session.query(CreditWallet).one().total_credits == after_reserve
    assert db_session.query(CreditTransaction).filter_by(transaction_type="refund").count() == 0


def test_delete_all_refunds_unfinished_jobs(app_client, auth_headers, queued, db_session):
    before = db_session.query(CreditWallet).one().total_credits
    _post(app_client, auth_headers)
    assert app_client.delete(JOBS, headers=auth_headers).status_code == 200
    db_session.expire_all()
    assert db_session.query(CreditWallet).one().total_credits == before


# --- N6 (#41): no debug-create route ------------------------------------------------------------

def test_debug_create_route_is_gone(app_client):
    assert app_client.post(f"{JOBS}/debug-create").status_code in (404, 405)
    paths = app_client.get("/openapi.json").json()["paths"]
    assert not any("debug" in p for p in paths)
    from src.app import app
    assert not any("debug-create" in getattr(r, "path", "") for r in app.routes)


# --- N7 (#42): the stored input name has no user text -------------------------------------------

def test_two_uploads_with_the_same_name_keep_separate_inputs(app_client, auth_headers, queued, db_session):
    first = _post(app_client, auth_headers, name="a.png", data=png_bytes(color=(255, 0, 0))).json()["id"]
    db_session.get(ProcessingJob, uuid.UUID(first)).status = "completed"  # the free plan runs one job at a time
    db_session.commit()
    second = _post(app_client, auth_headers, name="a.png", data=png_bytes(color=(0, 0, 255))).json()["id"]
    jobs = [db_session.get(ProcessingJob, uuid.UUID(i)) for i in (first, second)]
    assert jobs[0].input_file_path != jobs[1].input_file_path
    from src.storage import get_storage
    storage = get_storage()
    contents = [b"".join(storage.iter_bytes(j.input_file_path)) for j in jobs]
    assert contents[0] != contents[1]


def test_stored_input_name_contains_no_user_text(app_client, auth_headers, queued, db_session):
    job_id = _post(app_client, auth_headers, name="my secret holiday photo.png").json()["id"]
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    assert job.input_file_path == f"jobs/{job_id}/input/source.png"
    assert "holiday" not in job.input_file_path
    assert job.input_filename == "my secret holiday photo.png"  # kept only in the database


# --- N8 (#43): the cleanup task is registered under its scheduled name --------------------------

def test_beat_schedule_names_match_registered_tasks():
    from src.celery_app import celery_app
    schedule = celery_app.conf.beat_schedule
    assert schedule, "no beat schedule"
    for entry in schedule.values():
        assert entry["task"] in celery_app.tasks, f"{entry['task']} is not a registered task"
    assert "tasks.cleanup_expired_jobs" in celery_app.tasks


def test_cleanup_task_removes_files_of_expired_jobs(app_client, auth_headers, queued, db_session):
    from src.celery_app import celery_app
    from src.storage import get_storage

    job_id = _post(app_client, auth_headers).json()["id"]
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    storage = get_storage()
    assert storage.exists(job.input_file_path)
    job.retention_until = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()

    # what one beat tick does: send the scheduled task name to the (eager) worker
    task_name = next(e["task"] for e in celery_app.conf.beat_schedule.values() if "cleanup" in e["task"])
    result = celery_app.tasks[task_name].apply().get()
    assert result["status"] == "success" and result["cleaned_jobs"] >= 1
    assert not storage.exists(job.input_file_path)
    db_session.expire_all()
    assert db_session.get(ProcessingJob, job.id).files_deleted_at is not None


# --- N9 (#44): one target resolution per file type ----------------------------------------------

def test_stored_target_resolution_matches_the_output_size(app_client, auth_headers, queued, db_session):
    from src.utils import get_target_resolution
    job_id = _post(app_client, auth_headers, scale=4).json()["id"]  # 32x24 image, 4x = a true multiple
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    assert job.config["target_resolution"] == "128x96"
    assert (job.config["output_width"], job.config["output_height"]) == (128, 96)
    assert get_target_resolution(4, "image") == "2560x1440"  # the nominal fallback for jobs without real sizes
    job.status = "completed"  # the free plan runs one job at a time
    db_session.query(CreditWallet).one().purchased_credits += 100
    db_session.commit()

    r = app_client.post(JOBS, headers=auth_headers,
                        files={"file": ("v.mp4", mp4_bytes(960, 540), "video/mp4")}, data={"scale": "2"})
    assert r.status_code == 200, r.text
    vjob = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    assert vjob.config["target_resolution"] == "1920x1080"


def test_video_4k_target_resolution_is_3840x2160():
    from src.routes.jobs import _job_settings
    assert _job_settings(4, 0, 0, "mp4", "video")["target_resolution"] == "3840x2160"
    assert _job_settings(3, 0, 0, "mp4", "video")["target_resolution"] == "2560x1440"
    assert _job_settings(8, 0, 0, "png", "image")["target_resolution"] == "10240x5760"


# --- N5 (#40): the server reports its mode ------------------------------------------------------

def test_app_config_reports_upscale_mode(app_client):
    body = app_client.get("/api/v1/app/config").json()
    assert body["processing"]["upscale_mode"] == "cpu"  # conftest sets UPSCALE_MODE=cpu
    assert app_client.get("/api/v1/jobs/settings/upscale-mode").status_code in (404, 405, 422)


# --- #22: cursor pagination on the admin lists --------------------------------------------------

def _admin(client, db):
    headers = make_user(client, "root")
    user = db.query(User).filter_by(username="root").one()
    user.is_admin = True
    db.commit()
    return headers


def test_admin_lists_page_through_120_rows(app_client, db_session):
    headers = _admin(app_client, db_session)
    owner = db_session.query(User).one()
    for i in range(120):
        db_session.add(ProcessingJob(
            id=uuid.uuid4(), user_id=owner.id, job_type="image_upscale", status="completed",
            input_filename=f"f{i}.png", input_file_type="image", input_file_path=f"jobs/x/{i}.png",
            config={"scale": 2}, retention_until=datetime(2030, 1, 1),
            created_at=datetime(2026, 1, 1) + timedelta(seconds=i // 3),  # ties need the id
        ))
    db_session.commit()

    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 25, **({"cursor": cursor} if cursor else {})}
        body = app_client.get("/api/v1/admin/jobs", headers=headers, params=params).json()
        assert body["total"] == 120
        seen.extend(j["id"] for j in body["items"])
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            assert len(body["items"]) == 120 - 25 * (pages - 1)  # last page
            break
    assert pages == 5 and len(seen) == len(set(seen)) == 120
    assert all(j["user_email"] == "root@example.com"
               for j in app_client.get("/api/v1/admin/jobs", headers=headers, params={"limit": 3}).json()["items"])


def test_admin_cursor_is_stable_when_new_rows_arrive(app_client, db_session):
    headers = _admin(app_client, db_session)
    for i in range(6):
        make_user(app_client, f"user{i}")
    page1 = app_client.get("/api/v1/admin/users", headers=headers, params={"limit": 3}).json()
    assert len(page1["items"]) == 3 and page1["next_cursor"]
    make_user(app_client, "latecomer")  # newest row appears at the top
    page2 = app_client.get("/api/v1/admin/users", headers=headers,
                           params={"limit": 3, "cursor": page1["next_cursor"]}).json()
    ids1 = {u["id"] for u in page1["items"]}
    assert ids1.isdisjoint(u["id"] for u in page2["items"])  # nothing shifted into page 2
    assert "latecomer@example.com" not in {u["email"] for u in page2["items"]}


def test_admin_rejects_a_bad_cursor(app_client, db_session):
    headers = _admin(app_client, db_session)
    r = app_client.get("/api/v1/admin/users", headers=headers, params={"cursor": "nope"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_cursor"
