"""Real progress and ETA for video jobs (issue #10)."""

import subprocess
import sys
import textwrap
import threading
import time
import uuid
from datetime import datetime, timedelta

from src.models import CreditWallet, ProcessingJob, Subscription, User
from src.processors.runner import run_command


def test_runner_reports_progress_eta_and_heartbeats(tmp_path):
    script = tmp_path / "slow.py"
    script.write_text(textwrap.dedent("""
        import time
        print("PROGRESS: 10", flush=True)
        print("ETA: 30", flush=True)
        time.sleep(3.2)
        print("PROGRESS: 60", flush=True)
        time.sleep(0.5)
    """))
    updates = []
    result = run_command([sys.executable, str(script)], on_progress=lambda p, eta: updates.append((p, eta)),
                         heartbeat_seconds=1.0)
    assert result.returncode == 0
    pcts = [p for p, _ in updates]
    assert pcts[0] == 10 and 60 in pcts
    # heartbeats while stuck at 10%: same percent, ETA counting down from 30
    at_10 = [eta for p, eta in updates if p == 10]
    assert len(at_10) >= 3
    assert at_10[0] > at_10[-1] and at_10[-1] < 30


def test_tqdm_progress_is_parsed(tmp_path):
    script = tmp_path / "bar.py"
    script.write_text("import sys,time\nfor i in (5,50,95):\n    sys.stderr.write(f'\\r {i}%|####| {i}/100 [00:01<00:02]')\n    sys.stderr.flush(); time.sleep(0.6)\n")
    updates = []
    run_command([sys.executable, str(script)], on_progress=lambda p, eta: updates.append(p))
    assert [5, 50, 95] == [p for p in updates if p in (5, 50, 95)][:3]


def test_4k_video_job_writes_progress_and_eta(app_client, auth_headers, queued, db_session, tmp_path):
    from src.workers import run_job

    user = db_session.query(User).filter_by(username="alice").one()
    db_session.add(Subscription(user_id=user.id, plan_id="starter", status="active", billing_cycle="monthly",
                                current_period_start=datetime.utcnow(), current_period_end=datetime.utcnow() + timedelta(days=30)))
    db_session.query(CreditWallet).one().purchased_credits = 200.0
    db_session.commit()

    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=6",
                    "-c:v", "libx264", "-preset", "ultrafast", "-y", str(clip)], check=True)
    with open(clip, "rb") as f:
        r = app_client.post("/api/v1/jobs", headers=auth_headers, files={"file": ("clip.mp4", f, "video/mp4")},
                            data={"scale": "4", "output_format": "mp4"})
    assert r.status_code == 200, r.text
    job_id = uuid.UUID(r.json()["id"])

    samples = []
    outcome = {}
    worker = threading.Thread(target=lambda: outcome.update(run_job(str(job_id))))
    worker.start()
    while worker.is_alive():
        db_session.expire_all()
        job = db_session.get(ProcessingJob, job_id)
        samples.append((time.time(), job.status, job.progress_percentage, job.estimated_remaining_seconds))
        time.sleep(0.25)
    worker.join()
    assert outcome["status"] == "success", outcome

    processing = [s for s in samples if s[1] == "processing"]
    progress_values = sorted({s[2] for s in processing if s[2]})
    assert len(progress_values) >= 3, f"progress did not move: {progress_values}"
    assert any(s[3] is not None and s[3] > 0 for s in processing), "ETA never set while processing"
    # values only go up
    seen = [s[2] for s in processing]
    assert seen == sorted(seen)

    db_session.expire_all()
    job = db_session.get(ProcessingJob, job_id)
    assert (job.status, job.progress_percentage, job.estimated_remaining_seconds) == ("completed", 100, 0)
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(__import__("src.storage", fromlist=["get_storage"]).get_storage().local_path(job.output_file_path))],
                         capture_output=True, text=True).stdout.strip()
    assert out == "2560,1440"  # 640x360 source x 4: a true multiple (not forced to 3840x2160)
