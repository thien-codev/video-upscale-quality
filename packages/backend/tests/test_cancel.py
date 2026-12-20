"""Cancel stops the running job and refunds credits once (issue #6)."""

import os
import subprocess
import sys
import textwrap
import threading
import time
import uuid

import pytest

from src.models import CreditTransaction, CreditWallet, ProcessingJob
from src.processors.runner import run_command


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # a zombie still answers kill(0); check its state
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] != "Z"
    except FileNotFoundError:
        return False


def test_runner_kills_script_and_its_children(tmp_path):
    pidfile = tmp_path / "child.pid"
    script = tmp_path / "long.py"
    script.write_text(textwrap.dedent(f"""
        import subprocess, time, sys
        child = subprocess.Popen(["sleep", "300"])
        open({str(pidfile)!r}, "w").write(str(child.pid))
        for i in range(300):
            print(f"PROGRESS: {{i % 100}}", flush=True)
            time.sleep(1)
    """))
    started = time.time()
    flag = {"cancel": False}
    threading.Timer(1.5, lambda: flag.update(cancel=True)).start()
    result = run_command([sys.executable, str(script)], should_cancel=lambda: flag["cancel"])
    assert result.cancelled
    assert time.time() - started < 10
    child_pid = int(pidfile.read_text())
    time.sleep(0.2)
    assert not _alive(child_pid), "grandchild process survived the cancel"


def _make_video(path, seconds=60):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={seconds}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-y", str(path)], check=True)


def _ffmpeg_pids_for(fragment: str) -> list[int]:
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
    return [int(line.split()[0]) for line in out.splitlines()[1:] if "ffmpeg" in line and fragment in line]



def test_cancel_running_video_job_kills_ffmpeg_and_refunds_once(app_client, auth_headers, queued, db_session, tmp_path):
    from src.workers import run_job

    video = tmp_path / "long.mp4"
    _make_video(video)
    db_session.query(CreditWallet).one().purchased_credits = 100.0
    db_session.commit()
    start_balance = 130.0
    with open(video, "rb") as f:
        r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("long.mp4", f, "video/mp4")},
                            data={"scale": "2", "output_format": "mp4"})
    assert r.status_code == 200, r.text
    job_id = r.json()["id"]
    reserved = r.json()["credits_reserved"]
    wallet_after_reserve = db_session.query(CreditWallet).one().total_credits
    assert wallet_after_reserve == pytest.approx(start_balance - reserved)

    outcome = {}
    worker = threading.Thread(target=lambda: outcome.update(run_job(job_id, worker_id="test-worker")))
    worker.start()

    # wait until the job is really processing (ffmpeg running, progress reported)
    deadline = time.time() + 60
    while time.time() < deadline:
        db_session.expire_all()
        job = db_session.get(ProcessingJob, uuid.UUID(job_id))
        if job.status == "processing" and (job.progress_percentage or 0) > 0 and _ffmpeg_pids_for(job_id):
            break
        time.sleep(0.3)
    assert _ffmpeg_pids_for(job_id), "ffmpeg never started"

    t0 = time.time()
    r = app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=auth_headers)
    assert r.status_code == 204
    worker.join(timeout=15)
    stop_seconds = time.time() - t0
    assert not worker.is_alive()
    assert outcome["status"] == "cancelled"
    assert stop_seconds < 10, f"took {stop_seconds:.1f}s to stop"
    assert _ffmpeg_pids_for(job_id) == [], "ffmpeg still running after cancel"

    # cancelling again is a no-op: still one refund
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=auth_headers).status_code == 204

    db_session.expire_all()
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    assert job.status == "cancelled" and job.output_file_path is None
    refunds = db_session.query(CreditTransaction).filter_by(job_id=job.id, transaction_type="refund").all()
    assert len(refunds) == 1 and refunds[0].credit_amount == reserved
    assert db_session.query(CreditWallet).one().total_credits == pytest.approx(start_balance)
    assert f"revoked:{job_id}" in queued
    print(f"cancel -> worker stopped in {stop_seconds:.2f}s; refund {reserved} credits; ffmpeg left: 0")


def test_cancel_queued_job_refunds_and_worker_skips_it(app_client, auth_headers, queued, db_session):
    from src.workers import run_job
    from .conftest import png_bytes

    r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("a.png", png_bytes(), "image/png")}, data={"scale": "2"})
    job_id = r.json()["id"]
    assert app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=auth_headers).status_code == 204
    # the task was already in the queue: the worker must not process it or refund twice
    assert run_job(job_id)["status"] == "skipped"
    db_session.expire_all()
    job = db_session.get(ProcessingJob, uuid.UUID(job_id))
    assert job.status == "cancelled"
    assert db_session.query(CreditTransaction).filter_by(job_id=job.id, transaction_type="refund").count() == 1
    assert db_session.query(CreditWallet).one().total_credits == 30.0


def test_cannot_cancel_completed_job(app_client, auth_headers, queued, db_session):
    from src.workers import run_job
    from .conftest import png_bytes

    r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("a.png", png_bytes(), "image/png")}, data={"scale": "2"})
    job_id = r.json()["id"]
    assert run_job(job_id)["status"] == "success"
    r = app_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=auth_headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "job_not_cancellable"
    db_session.expire_all()
    assert db_session.query(CreditTransaction).filter_by(transaction_type="refund").count() == 0


def test_failed_job_refund_is_not_doubled_by_a_later_cancel(app_client, auth_headers, queued, db_session):
    from src.ledger import refund_job

    from .conftest import png_bytes
    r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("a.png", png_bytes(), "image/png")}, data={"scale": "2"})
    job = db_session.get(ProcessingJob, uuid.UUID(r.json()["id"]))
    assert refund_job(db_session, job, "first") is True
    assert refund_job(db_session, job, "second") is False
    db_session.commit()
    assert db_session.query(CreditTransaction).filter_by(job_id=job.id, transaction_type="refund").count() == 1
