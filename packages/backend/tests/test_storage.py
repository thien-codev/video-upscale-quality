"""Shared job storage: local and S3-compatible backends (issue #11)."""

import io
from datetime import datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from src.storage import LocalStorage, S3Storage, input_key, output_key, job_prefix, safe_filename

from .conftest import png_bytes


def _roundtrip(storage):
    key = input_key("job-1", "my photo.png")
    storage.save_fileobj(io.BytesIO(b"hello world"), key)
    assert storage.exists(key)
    assert storage.size(key) == 11
    assert b"".join(storage.iter_bytes(key)) == b"hello world"
    with storage.local_copy(key) as path:
        assert path.read_bytes() == b"hello world"

    out = output_key("job-1", "my photo_2k.png")
    with storage.output_dir("job-1") as d:
        (d / "res.png").write_bytes(b"result")
        storage.put_file(d / "res.png", out)
    assert b"".join(storage.iter_bytes(out)) == b"result"

    assert storage.delete_prefix(job_prefix("job-1")) == 2
    assert not storage.exists(key) and not storage.exists(out)


def test_keys_are_per_job_and_safe():
    assert input_key("abc", "../../etc/passwd") == "jobs/abc/input/source"
    assert safe_filename("a/b\\c?.png") == "c_.png" or "/" not in safe_filename("a/b\\c?.png")
    # same filename in two jobs never collides
    assert input_key("j1", "x.png") != input_key("j2", "x.png")


def test_local_backend_roundtrip(tmp_path):
    _roundtrip(LocalStorage(str(tmp_path)))


def test_local_backend_resolves_legacy_absolute_paths(tmp_path):
    legacy = tmp_path / "old" / "job_temp_x.png"
    legacy.parent.mkdir()
    legacy.write_bytes(b"x")
    storage = LocalStorage(str(tmp_path / "root"))
    assert storage.exists(str(legacy))
    assert storage.local_path(str(legacy)) == legacy


def test_local_backend_rejects_keys_outside_root(tmp_path):
    with pytest.raises(ValueError):
        LocalStorage(str(tmp_path)).exists("jobs/../../outside")


@mock_aws
def test_s3_backend_roundtrip():
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket="upscale-test")
    storage = S3Storage(bucket="upscale-test", prefix="dev", client=client)
    _roundtrip(storage)
    # objects live under the configured prefix
    storage.save_fileobj(io.BytesIO(b"x"), "jobs/j/input/a.png")
    keys = [o["Key"] for o in client.list_objects_v2(Bucket="upscale-test")["Contents"]]
    assert keys == ["dev/jobs/j/input/a.png"]


def test_upload_process_download_with_local_backend(app_client, auth_headers, queued, db_session):
    """API stores the upload by job key, the worker reads it and writes the result
    through storage, and download streams it back."""
    from src.models import ProcessingJob
    from src.workers import run_job

    r = app_client.post("/api/v1/jobs", headers=auth_headers,
                        files={"file": ("same.png", png_bytes(), "image/png")},
                        data={"scale": "2", "output_format": "png"})
    assert r.status_code == 200, r.text
    job_id = r.json()["id"]
    job = db_session.get(ProcessingJob, __import__("uuid").UUID(job_id))
    assert job.input_file_path == f"jobs/{job_id}/input/source.png"

    assert run_job(job_id)["status"] == "success"
    db_session.expire_all()
    job = db_session.get(ProcessingJob, job.id)
    assert job.status == "completed", job.error_message
    assert job.output_file_path == f"jobs/{job_id}/output/same_upscaled.png"

    d = app_client.get(f"/api/v1/jobs/{job_id}/download", headers=auth_headers)
    assert d.status_code == 200
    from PIL import Image
    assert Image.open(io.BytesIO(d.content)).size == (64, 48)


def test_two_uploads_with_the_same_name_do_not_collide(app_client, auth_headers, queued, db_session):
    a = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("x.png", png_bytes(color=(255, 0, 0)), "image/png")}, data={"scale": "2"})
    # anonymous upload (the free plan allows one active job at a time)
    b = app_client.post("/api/v1/jobs", files={"file": ("x.png", png_bytes(color=(0, 0, 255)), "image/png")}, data={"scale": "2"})
    assert a.status_code == b.status_code == 200
    from src.storage import get_storage
    from src.models import ProcessingJob
    import uuid
    ka = db_session.get(ProcessingJob, uuid.UUID(a.json()["id"])).input_file_path
    kb = db_session.get(ProcessingJob, uuid.UUID(b.json()["id"])).input_file_path
    assert ka != kb
    assert b"".join(get_storage().iter_bytes(ka)) != b"".join(get_storage().iter_bytes(kb))


def test_cleanup_deletes_files_after_retention_but_keeps_the_job(app_client, auth_headers, queued, db_session):
    import uuid
    from src.models import ProcessingJob
    from src.storage import get_storage
    from src.tasks import cleanup_expired_files

    r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("old.png", png_bytes(), "image/png")}, data={"scale": "2"})
    job = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    key = job.input_file_path
    assert get_storage().exists(key)

    assert cleanup_expired_files(db_session, now=datetime.utcnow()) == 0  # not expired yet
    assert cleanup_expired_files(db_session, now=job.retention_until + timedelta(seconds=1)) == 1
    db_session.expire_all()
    job = db_session.get(ProcessingJob, job.id)
    assert not get_storage().exists(key)
    assert job.files_deleted_at is not None
