"""Run an upscaler script as a subprocess with live progress and cancellation.

The script runs in its own process group, so cancelling kills it and anything
it started (ffmpeg, Python children). Progress is read from either stream:

    PROGRESS: 42        our scripts (stdout)
    ETA: 17             our scripts, seconds left (stdout)
     42%|████   | ...    tqdm bars (stderr, e.g. the MLX GPU script)

Callbacks run on the caller's thread (safe for a SQLAlchemy session).
"""

from __future__ import annotations

import logging
import os
import queue
import re
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

logger = logging.getLogger(__name__)

PROGRESS_RE = re.compile(r"PROGRESS:\s*(\d+(?:\.\d+)?)")
ETA_RE = re.compile(r"^ETA:\s*(\d+(?:\.\d+)?)")
TQDM_RE = re.compile(r"(\d{1,3})%\|")

KILL_GRACE_SECONDS = 5


@dataclass
class RunResult:
    returncode: Optional[int]
    stdout: str = ""
    stderr: str = ""
    cancelled: bool = False
    timed_out: bool = False
    duration_seconds: float = 0.0
    progress_updates: list = field(default_factory=list)


def _pump(stream, name: str, events: "queue.Queue", sink: list) -> None:
    buf = ""
    while True:
        chunk = stream.read(1)
        if not chunk:
            break
        if chunk in ("\n", "\r"):  # tqdm redraws with \r
            if buf:
                sink.append(buf)
                events.put((name, buf))
            buf = ""
        else:
            buf += chunk
    if buf:
        sink.append(buf)
        events.put((name, buf))
    stream.close()


def kill_process_group(proc: subprocess.Popen) -> None:
    """SIGTERM the whole group, then SIGKILL whatever is left after a grace period."""
    try:
        pgid = os.getpgid(proc.pid)
    except ProcessLookupError:
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.time() + KILL_GRACE_SECONDS
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    try:
        os.killpg(pgid, signal.SIGKILL)  # children may outlive the leader
    except ProcessLookupError:
        pass
    proc.wait()


def run_command(
    cmd: list[str],
    *,
    on_progress: Optional[Callable[[int, Optional[float]], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    timeout: Optional[float] = None,
    poll_interval: float = 0.5,
    cancel_check_interval: float = 1.0,
    heartbeat_seconds: float = 10.0,
) -> RunResult:
    """Run cmd; call on_progress(percent, eta_seconds) as progress arrives (and
    at least every heartbeat_seconds once there is progress, with a fresh ETA),
    and poll should_cancel() about once a second."""
    start = time.time()
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        start_new_session=True,  # own process group -> killable as a unit
    )
    events: "queue.Queue" = queue.Queue()
    out_lines: list[str] = []
    err_lines: list[str] = []
    threads = [
        threading.Thread(target=_pump, args=(proc.stdout, "stdout", events, out_lines), daemon=True),
        threading.Thread(target=_pump, args=(proc.stderr, "stderr", events, err_lines), daemon=True),
    ]
    for t in threads:
        t.start()

    result = RunResult(returncode=None)
    last_pct: Optional[int] = None
    last_eta: Optional[float] = None
    last_cancel_check = 0.0
    last_report = 0.0
    last_eta_at = 0.0

    def report():
        nonlocal last_report
        eta = last_eta
        if eta is not None:  # the script's ETA ages while we wait for the next line
            eta = max(0.0, eta - (time.time() - last_eta_at))
        elif last_pct:  # estimate from elapsed time
            elapsed = time.time() - start
            eta = elapsed * (100 - last_pct) / last_pct
        last_report = time.time()
        result.progress_updates.append((round(last_report - start, 1), last_pct, None if eta is None else round(eta)))
        on_progress(last_pct, eta)

    def drain():
        nonlocal last_pct, last_eta, last_eta_at
        changed = False
        while True:
            try:
                name, line = events.get_nowait()
            except queue.Empty:
                break
            if name == "stdout":
                logger.debug("script: %s", line)
            m = PROGRESS_RE.search(line) or (TQDM_RE.search(line) if name == "stderr" else None)
            if m:
                pct = max(0, min(100, int(float(m.group(1)))))
                if pct != last_pct:
                    last_pct = pct
                    changed = True
            m = ETA_RE.search(line)
            if m:
                last_eta = float(m.group(1))
                last_eta_at = time.time()
                changed = True
        if on_progress and last_pct is not None:
            if changed or time.time() - last_report >= heartbeat_seconds:
                report()

    while True:
        finished = proc.poll() is not None
        drain()
        if finished:
            break
        now = time.time()
        if should_cancel and now - last_cancel_check >= cancel_check_interval:
            last_cancel_check = now
            if should_cancel():
                logger.info("Cancelling subprocess group of pid %s", proc.pid)
                kill_process_group(proc)
                result.cancelled = True
                break
        if timeout and now - start > timeout:
            logger.error("Subprocess timed out after %ss; killing", timeout)
            kill_process_group(proc)
            result.timed_out = True
            break
        time.sleep(poll_interval)

    for t in threads:
        t.join(timeout=5)
    drain()
    result.returncode = proc.returncode
    result.stdout = "\n".join(out_lines)
    result.stderr = "\n".join(err_lines)
    result.duration_seconds = time.time() - start
    return result
