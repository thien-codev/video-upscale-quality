"""Signed, typed result URLs, thumbnails and previews (issue #21)."""

import json
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from .conftest import make_user, png_bytes


def _probe(path_or_bytes, tmp_path, name="probe.bin"):
    p = tmp_path / name
    p.write_bytes(path_or_bytes)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height:format=duration,format_name",
                          "-of", "json", str(p)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _image_job(client, headers=None):
    from src.workers import run_job
    r = client.post("/api/v1/jobs", headers=headers or {}, data={"scale": "2"},
                    files={"file": ("a.png", png_bytes((200, 100)), "image/png")})
    assert r.status_code == 200, r.text
    assert run_job(r.json()["id"])["status"] == "success"
    return r.json()


def _video_job(db, user_id, tmp_path, ext="mp4", seconds=8):
    """A completed video job whose output file was made with ffmpeg (no upscaling run)."""
    from src.models import ProcessingJob
    from src.storage import get_storage, output_key

    job_id = uuid.uuid4()
    src = tmp_path / f"clip.{ext}"
    codec = ["-c:v", "libx264"] if ext == "mp4" else ["-c:v", "libvpx", "-b:v", "500k"]
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=960x540:rate=24:duration={seconds}",
                    *codec, "-pix_fmt", "yuv420p", "-y", str(src)], check=True)
    key = output_key(job_id, f"clip_1080p.{ext}")
    get_storage().put_file(src, key)
    db.add(ProcessingJob(id=job_id, user_id=user_id, job_type="video_upscale", status="completed",
                         input_filename=f"clip.{ext}", input_file_type="video", input_file_path=f"jobs/{job_id}/input/clip.{ext}",
                         output_file_path=key, config={"scale": 2, "output_format": ext}, progress_percentage=100,
                         retention_until=datetime(2035, 1, 1)))
    db.commit()
    return str(job_id)


def _links(client, job_id, headers):
    r = client.get(f"/api/v1/jobs/{job_id}/links", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_signed_image_url_needs_no_header_and_has_the_right_type(app_client, queued):
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    links = _links(app_client, job["id"], headers)
    assert links["content_type"] == "image/png" and links["filename"].endswith(".png")
    assert links["expires_in"] == 300

    plain = app_client.__class__(app_client.app)  # a client with no auth header and no cookies
    r = plain.get(links["download_url"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert "inline" in r.headers["content-disposition"]
    attach = plain.get(links["download_url"] + "&download=1")
    assert "attachment" in attach.headers["content-disposition"]


def test_authenticated_download_uses_the_real_media_type(app_client, queued):
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    r = app_client.get(f"/api/v1/jobs/{job['id']}/download", headers=headers)
    assert r.headers["content-type"] == "image/png"


def test_signed_url_expires(app_client, queued):
    from src.signing import sign_params
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    ok = sign_params(job["id"], "file", ttl=60)
    assert app_client.get(f"/api/v1/jobs/{job['id']}/file", params=ok).status_code == 200
    expired = sign_params(job["id"], "file", ttl=-1)
    r = app_client.get(f"/api/v1/jobs/{job['id']}/file", params=expired)
    assert r.status_code == 403 and r.json()["error"]["code"] == "link_expired"


def test_signature_is_bound_to_job_and_kind(app_client, queued):
    from src.signing import sign_params
    headers = make_user(app_client)
    a = _image_job(app_client, headers)
    from src.models import ProcessingJob  # noqa: F401
    # a signature made for the thumbnail does not open the file, and one job's does not open another
    thumb_sig = sign_params(a["id"], "thumbnail")
    r = app_client.get(f"/api/v1/jobs/{a['id']}/file", params=thumb_sig)
    assert r.status_code == 403 and r.json()["error"]["code"] == "invalid_signature"
    other = sign_params(uuid.uuid4(), "file")
    assert app_client.get(f"/api/v1/jobs/{a['id']}/file", params=other).status_code == 403
    tampered = sign_params(a["id"], "file")
    tampered["exp"] += 3600
    assert app_client.get(f"/api/v1/jobs/{a['id']}/file", params=tampered).status_code == 403
    assert app_client.get(f"/api/v1/jobs/{a['id']}/file").status_code == 403


def test_links_require_ownership_or_guest_token(app_client, queued):
    a = make_user(app_client, "alice")
    b = make_user(app_client, "bobby")
    job = _image_job(app_client, a)
    assert app_client.get(f"/api/v1/jobs/{job['id']}/links", headers=b).status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job['id']}/links").status_code == 404

    guest = _image_job(app_client)
    assert app_client.get(f"/api/v1/jobs/{guest['id']}/links").status_code == 404
    ok = app_client.get(f"/api/v1/jobs/{guest['id']}/links", headers={"X-Job-Token": guest["access_token"]})
    assert ok.status_code == 200


def test_links_for_unfinished_job_is_409(app_client, queued):
    headers = make_user(app_client)
    r = app_client.post("/api/v1/jobs", headers=headers, data={"scale": "2"},
                        files={"file": ("a.png", png_bytes(), "image/png")})
    r = app_client.get(f"/api/v1/jobs/{r.json()['id']}/links", headers=headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "job_not_completed"


def test_image_thumbnail_and_preview(app_client, queued, tmp_path):
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    links = _links(app_client, job["id"], headers)
    t = app_client.get(links["thumbnail_url"])
    assert t.status_code == 200 and t.headers["content-type"] == "image/jpeg"
    info = _probe(t.content, tmp_path, "t.jpg")["streams"][0]
    assert info["codec_name"] == "mjpeg" and max(info["width"], info["height"]) <= 480
    p = app_client.get(links["preview_url"])
    assert p.status_code == 200 and p.headers["content-type"] == "image/jpeg"


@pytest.mark.parametrize("ext,mime", [("mp4", "video/mp4"), ("webm", "video/webm")])
def test_video_signed_url_type_thumbnail_and_preview_clip(app_client, db_session, tmp_path, ext, mime):
    from src.models import User
    headers = make_user(app_client)
    user = db_session.query(User).one()
    job_id = _video_job(db_session, user.id, tmp_path, ext=ext)
    links = _links(app_client, job_id, headers)
    assert links["content_type"] == mime

    f = app_client.get(links["download_url"])
    assert f.status_code == 200 and f.headers["content-type"] == mime
    probe = _probe(f.content, tmp_path, f"full.{ext}")
    assert probe["streams"][0]["codec_name"] in ("h264", "vp8")

    # players seek with Range requests
    rng = app_client.get(links["download_url"], headers={"Range": "bytes=0-99"})
    assert rng.status_code == 206 and len(rng.content) == 100

    thumb = app_client.get(links["thumbnail_url"])
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"
    tinfo = _probe(thumb.content, tmp_path, "vt.jpg")["streams"][0]
    assert max(tinfo["width"], tinfo["height"]) <= 480

    prev = app_client.get(links["preview_url"])
    assert prev.status_code == 200 and prev.headers["content-type"] == "video/mp4"
    pinfo = _probe(prev.content, tmp_path, "prev.mp4")
    assert pinfo["streams"][0]["codec_name"] == "h264" and pinfo["streams"][0]["height"] == 480
    assert float(pinfo["format"]["duration"]) <= 5.2


def test_thumbnail_is_built_once(app_client, queued, db_session, monkeypatch):
    from src import media
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    links = _links(app_client, job["id"], headers)
    calls = []
    real = media.make_thumbnail
    monkeypatch.setattr("src.routes.results.make_thumbnail", lambda s, d: (calls.append(1), real(s, d))[1])
    app_client.get(links["thumbnail_url"])
    app_client.get(links["thumbnail_url"])
    assert len(calls) == 1


def test_expired_retention_is_410(app_client, queued, db_session):
    from src.models import ProcessingJob
    from src.storage import get_storage
    headers = make_user(app_client)
    job = _image_job(app_client, headers)
    row = db_session.get(ProcessingJob, uuid.UUID(job["id"]))
    get_storage().delete(row.output_file_path)
    r = app_client.get(f"/api/v1/jobs/{job['id']}/links", headers=headers)
    assert r.status_code == 410 and r.json()["error"]["code"] == "output_expired"
