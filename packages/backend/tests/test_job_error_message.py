"""Failed jobs show the owner a readable message, never a Python traceback."""
from src.workers import _user_error_message

TRACEBACK = (
    "Traceback (most recent call last):\n"
    '  File "scripts/video/upscale_video_cpu.py", line 38, in probe\n'
    "subprocess.CalledProcessError: Command '['ffprobe', '-v', 'error', 'x.mp4']' returned non-zero exit status 1."
)


def test_unreadable_video_gets_a_plain_message():
    msg = _user_error_message(Exception(TRACEBACK))
    assert "Traceback" not in msg and "ffprobe" not in msg
    assert "could not be read" in msg


def test_other_tracebacks_are_hidden_too():
    msg = _user_error_message(Exception("Traceback (most recent call last):\n  File x\nValueError: boom"))
    assert "Traceback" not in msg and "boom" not in msg


def test_short_errors_do_not_leak_paths():
    msg = _user_error_message(Exception("FileNotFoundError: /data/uploads/abc/in.mp4"))
    assert "/data" not in msg
    assert msg.startswith("Processing failed")
