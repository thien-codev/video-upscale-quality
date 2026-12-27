"""Streamed size limits and resumable uploads (issue #19)."""

from datetime import datetime, timedelta

import pytest

from .conftest import make_user, png_bytes

HEAD = {"Content-Type": "application/offset+octet-stream"}


def _create(client, headers, data, name="photo.png", **extra):
    body = {"filename": name, "size": len(data), "scale": 2, **extra}
    r = client.post("/api/v1/uploads", headers=headers, json=body)
    return r


def _patch(client, headers, upload_id, offset, chunk):
    return client.patch(f"/api/v1/uploads/{upload_id}", headers={**headers, **HEAD, "Upload-Offset": str(offset)},
                        content=chunk)


def _big_png():
    import io
    import os
    from PIL import Image
    buf = io.BytesIO()
    Image.frombytes("RGB", (400, 300), os.urandom(400 * 300 * 3)).save(buf, "PNG")
    return buf.getvalue()


def test_upload_in_chunks_then_complete_creates_the_job(app_client, queued, db_session):
    headers = make_user(app_client)
    data = _big_png()
    assert len(data) > 300_000
    r = _create(app_client, headers, data)
    assert r.status_code == 201, r.text
    up = r.json()
    assert up["offset"] == 0 and up["complete"] is False and up["access_token"] is None

    # not complete yet
    r = app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "upload_incomplete"

    offset = 0
    for size in (100_000, 100_000, len(data)):
        chunk = data[offset:offset + size]
        r = _patch(app_client, headers, up["upload_id"], offset, chunk)
        assert r.status_code == 204, r.text
        offset += len(chunk)
        assert r.headers["upload-offset"] == str(offset)
        if offset >= len(data):
            break
    h = app_client.head(f"/api/v1/uploads/{up['upload_id']}", headers=headers)
    assert h.headers["upload-offset"] == str(len(data)) and h.headers["upload-length"] == str(len(data))

    done = app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=headers)
    assert done.status_code == 200, done.text
    job = done.json()
    assert job["status"] in ("pending", "queued") and job["input_filename"] == "photo.png"
    assert len(queued) == 1
    # the stored input is byte-identical to what was uploaded
    from src.models import ProcessingJob
    from src.storage import get_storage
    row = db_session.get(ProcessingJob, __import__("uuid").UUID(job["id"]))
    stored = b"".join(get_storage().iter_bytes(row.input_file_path))
    assert stored == data


def test_resume_from_the_server_offset_after_a_lost_response(app_client, queued):
    headers = make_user(app_client)
    data = _big_png()
    up = _create(app_client, headers, data).json()
    assert _patch(app_client, headers, up["upload_id"], 0, data[:150_000]).status_code == 204
    # the client did not see the 204 and asks where the server is
    offset = int(app_client.head(f"/api/v1/uploads/{up['upload_id']}", headers=headers).headers["upload-offset"])
    assert offset == 150_000
    # resending the same chunk from the old offset is refused and says where to continue
    r = _patch(app_client, headers, up["upload_id"], 0, data[:150_000])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "offset_mismatch" and r.json()["error"]["details"]["offset"] == 150_000
    assert r.headers["upload-offset"] == "150000"
    # continue from the offset
    assert _patch(app_client, headers, up["upload_id"], offset, data[offset:]).status_code == 204
    assert app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=headers).status_code == 200


def test_complete_is_safe_to_repeat(app_client, queued):
    headers = make_user(app_client)
    data = png_bytes()
    up = _create(app_client, headers, data).json()
    _patch(app_client, headers, up["upload_id"], 0, data)
    a = app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=headers).json()
    b = app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=headers).json()
    assert a["id"] == b["id"] and len(queued) == 1
    # and no more chunks are accepted
    assert _patch(app_client, headers, up["upload_id"], len(data), b"x").status_code == 409


def test_declared_size_over_the_limit_is_413(app_client, monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 1)
    headers = make_user(app_client)
    r = app_client.post("/api/v1/uploads", headers=headers, json={"filename": "big.png", "size": 2 * 1024 * 1024})
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"


def test_chunk_past_the_declared_size_is_413_and_keeps_nothing_extra(app_client):
    headers = make_user(app_client)
    data = png_bytes()
    up = _create(app_client, headers, data).json()
    r = _patch(app_client, headers, up["upload_id"], 0, data + b"extra")
    assert r.status_code == 413 and r.json()["error"]["code"] == "upload_exceeds_size"
    assert app_client.head(f"/api/v1/uploads/{up['upload_id']}", headers=headers).headers["upload-offset"] == "0"


def test_chunk_over_the_chunk_limit_is_413(app_client, monkeypatch):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "upload_chunk_max_mb", 1)
    headers = make_user(app_client)
    size = 3 * 1024 * 1024
    up = app_client.post("/api/v1/uploads", headers=headers, json={"filename": "a.png", "size": size}).json()
    r = _patch(app_client, headers, up["upload_id"], 0, b"0" * (2 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["error"]["code"] == "chunk_too_large"


def test_single_request_upload_over_the_limit_is_413_before_the_body_is_read(app_client, monkeypatch, queued):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 1)
    headers = make_user(app_client)
    big = b"\x89PNG" + b"0" * (3 * 1024 * 1024)
    r = app_client.post("/api/v1/jobs", headers=headers, data={"scale": "2"}, files={"file": ("a.png", big, "image/png")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"
    assert queued == []


def test_streamed_body_without_content_length_is_cut_off_with_413(app_client, monkeypatch, queued):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 1)
    headers = make_user(app_client)

    def body():
        yield b"--b\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.png\"\r\nContent-Type: image/png\r\n\r\n"
        for _ in range(4):
            yield b"0" * (1024 * 1024)
        yield b"\r\n--b--\r\n"

    r = app_client.post("/api/v1/jobs", headers={**headers, "Content-Type": "multipart/form-data; boundary=b"}, content=body())
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"


def test_file_over_the_limit_inside_create_jobs_is_413(app_client, monkeypatch, queued):
    from src.config import get_settings
    monkeypatch.setattr(get_settings(), "max_file_size_mb", 1)
    headers = make_user(app_client)
    # 1.2 MB: passes the body-size middleware (1 MB + 1 MB overhead) but not the per-file limit
    data = b"\x89PNG" + b"0" * int(1.2 * 1024 * 1024)
    r = app_client.post("/api/v1/jobs", headers=headers, data={"scale": "2"}, files={"file": ("a.png", data, "image/png")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"


def test_other_users_cannot_touch_an_upload(app_client):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    data = png_bytes()
    up = _create(app_client, a, data).json()
    assert _patch(app_client, b, up["upload_id"], 0, data).status_code == 404
    assert app_client.head(f"/api/v1/uploads/{up['upload_id']}", headers=b).status_code == 404
    assert app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=b).status_code == 404
    assert app_client.get(f"/api/v1/uploads/{up['upload_id']}").status_code == 404


def test_guest_upload_uses_one_token_for_upload_and_job(app_client, queued):
    data = png_bytes()
    r = app_client.post("/api/v1/uploads", json={"filename": "a.png", "size": len(data), "scale": 2})
    assert r.status_code == 201, r.text
    up = r.json()
    tok = {"X-Job-Token": up["access_token"]}
    assert up["access_token"]
    assert _patch(app_client, {}, up["upload_id"], 0, data).status_code == 404  # no token
    assert _patch(app_client, tok, up["upload_id"], 0, data).status_code == 204
    done = app_client.post(f"/api/v1/uploads/{up['upload_id']}/complete", headers=tok)
    assert done.status_code == 200, done.text
    job_id = done.json()["id"]
    assert done.json()["access_token"] is None
    assert app_client.get(f"/api/v1/jobs/{job_id}").status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job_id}", headers=tok).status_code == 200


def test_upload_is_checked_against_plan_limits_up_front(app_client):
    headers = make_user(app_client)
    # without the file's pixel size the output (and so the plan limit) is not known yet: checked on complete
    assert app_client.post("/api/v1/uploads", headers=headers, json={"filename": "a.mp4", "size": 1000, "scale": 4}).status_code == 201
    r = app_client.post("/api/v1/uploads", headers=headers, json={"filename": "a.mp4", "size": 1000, "scale": 4,
                                                                  "source_width": 1280, "source_height": 720})
    assert r.status_code == 403 and r.json()["error"]["code"] == "plan_resolution_limit"
    assert app_client.post("/api/v1/uploads", headers=headers, json={"filename": "a.txt", "size": 5}).status_code == 400


def test_expired_unfinished_uploads_are_cleaned_up(app_client, db_session):
    from src.models import UploadSession
    from src.routes.uploads import cleanup_expired_uploads, part_path
    headers = make_user(app_client)
    data = png_bytes()
    up = _create(app_client, headers, data).json()
    _patch(app_client, headers, up["upload_id"], 0, data[:100])
    sid = __import__("uuid").UUID(up["upload_id"])
    assert part_path(sid).exists()
    assert cleanup_expired_uploads(db_session) == 0
    db_session.get(UploadSession, sid).expires_at = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert app_client.head(f"/api/v1/uploads/{up['upload_id']}", headers=headers).status_code == 404
    assert cleanup_expired_uploads(db_session) == 1
    assert not part_path(sid).exists()
