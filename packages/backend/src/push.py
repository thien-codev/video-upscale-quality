"""Push notifications when a job finishes or fails (issue #20).

`PUSH_BACKEND`: log (default; writes what would be sent, for development and tests),
fcm (Android, FCM HTTP v1), apns (iOS, APNs over HTTP/2) or both. FCM and APNs need the
credentials in config.py; without them the server logs a warning and sends nothing.

A job's terminal state is announced once: the first caller sets jobs.push_sent_at with an
atomic UPDATE, so a retried worker or a second event cannot send a duplicate.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Device, ProcessingJob

logger = logging.getLogger(__name__)

PUSH_STATES = ("completed", "failed")
FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
APNS_HOSTS = {True: "https://api.sandbox.push.apple.com", False: "https://api.push.apple.com"}


class PushError(Exception):
    """Sending failed. `token_invalid` means the device token is dead and should be deleted."""

    def __init__(self, message: str, token_invalid: bool = False):
        super().__init__(message)
        self.token_invalid = token_invalid


def build_message(job: ProcessingJob) -> dict:
    kind = "video" if job.input_file_type == "video" else "photo"
    if job.status == "completed":
        title, body = "Your upscaled " + kind + " is ready", f"{job.input_filename} finished processing."
    else:
        title, body = "Processing failed", f"{job.input_filename} could not be processed. Your credits were refunded."
    return {"title": title, "body": body,
            "data": {"job_id": str(job.id), "status": job.status, "deep_link": f"upscale://jobs/{job.id}"}}


# ---------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------

sent_log: list[dict] = []  # what the "log" backend sent; tests read it


def _send_log(device: Device, message: dict) -> None:
    logger.info("push (log backend) to %s device %s: %s", device.platform, device.id, message["title"])
    sent_log.append({"device_id": str(device.id), "platform": device.platform, **message})


_fcm_cache: dict = {}


def _fcm_access_token(settings) -> tuple[str, str]:
    """OAuth2 access token for FCM from the service account file. Returns (token, project_id)."""
    now = time.time()
    if _fcm_cache.get("exp", 0) > now + 60:
        return _fcm_cache["token"], _fcm_cache["project"]
    info = json.loads(Path(settings.fcm_service_account_file).read_text())
    from jose import jwt

    assertion = jwt.encode(
        {"iss": info["client_email"], "scope": FCM_SCOPE, "aud": info["token_uri"], "iat": int(now), "exp": int(now) + 3600},
        info["private_key"], algorithm="RS256")
    r = requests.post(info["token_uri"], data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                                "assertion": assertion}, timeout=10)
    if r.status_code != 200:
        raise PushError(f"FCM auth failed: HTTP {r.status_code}")
    body = r.json()
    _fcm_cache.update(token=body["access_token"], exp=now + int(body.get("expires_in", 3600)),
                      project=settings.fcm_project_id or info.get("project_id"))
    return _fcm_cache["token"], _fcm_cache["project"]


def _send_fcm(device: Device, message: dict) -> None:
    settings = get_settings()
    if not settings.fcm_service_account_file:
        raise PushError("FCM_SERVICE_ACCOUNT_FILE is not set")
    token, project = _fcm_access_token(settings)
    r = requests.post(
        f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
        headers={"Authorization": f"Bearer {token}"}, timeout=10,
        json={"message": {"token": device.token,
                          "notification": {"title": message["title"], "body": message["body"]},
                          "data": message["data"], "android": {"priority": "HIGH"}}})
    if r.status_code == 200:
        return
    status = (r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}).get("status")
    raise PushError(f"FCM HTTP {r.status_code} {status}", token_invalid=status in ("UNREGISTERED", "INVALID_ARGUMENT")
                    and r.status_code in (400, 404))


def _apns_jwt(settings) -> str:
    from jose import jwt

    key = Path(settings.apns_private_key_path).read_text()
    return jwt.encode({"iss": settings.apns_team_id, "iat": int(time.time())}, key, algorithm="ES256",
                      headers={"kid": settings.apns_key_id})


def _send_apns(device: Device, message: dict) -> None:
    settings = get_settings()
    if not (settings.apns_key_id and settings.apns_team_id and settings.apns_bundle_id and settings.apns_private_key_path):
        raise PushError("APNs is not configured (APNS_KEY_ID, APNS_TEAM_ID, APNS_BUNDLE_ID, APNS_PRIVATE_KEY_PATH)")
    import httpx

    payload = {"aps": {"alert": {"title": message["title"], "body": message["body"]}, "sound": "default"},
               **message["data"]}
    with httpx.Client(http2=True, timeout=10) as client:
        r = client.post(f"{APNS_HOSTS[settings.apns_use_sandbox]}/3/device/{device.token}", json=payload,
                        headers={"authorization": f"bearer {_apns_jwt(settings)}", "apns-topic": settings.apns_bundle_id,
                                 "apns-push-type": "alert", "apns-priority": "10"})
    if r.status_code == 200:
        return
    reason = r.json().get("reason") if r.content else None
    raise PushError(f"APNs HTTP {r.status_code} {reason}",
                    token_invalid=r.status_code == 410 or reason in ("BadDeviceToken", "Unregistered"))


def transport_for(device: Device):
    backend = get_settings().push_backend
    if backend == "log":
        return _send_log
    if device.platform == "android" and backend in ("fcm", "both"):
        return _send_fcm
    if device.platform == "ios" and backend in ("apns", "both"):
        return _send_apns
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def notify_job_finished(db: Session, job_id) -> int:
    """Push the job's terminal state to its owner's devices, once. Returns how many were sent.
    Safe to call several times and from several workers; never raises."""
    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if job is None or job.user_id is None or job.status not in PUSH_STATES:
            return 0
        # Claim the notification atomically: only the caller whose UPDATE changes a row sends
        claimed = db.query(ProcessingJob).filter(
            ProcessingJob.id == job_id, ProcessingJob.push_sent_at.is_(None)
        ).update({ProcessingJob.push_sent_at: datetime.utcnow()}, synchronize_session=False)
        db.commit()
        if not claimed:
            return 0
        db.refresh(job)
        message = build_message(job)
        sent = 0
        for device in db.query(Device).filter(Device.user_id == job.user_id).all():
            send = transport_for(device)
            if send is None:
                continue
            try:
                send(device, message)
                sent += 1
            except PushError as e:
                logger.warning("push to device %s failed: %s", device.id, e)
                if e.token_invalid:
                    db.delete(device)
                    db.commit()
            except Exception:
                logger.exception("push to device %s failed", device.id)
        return sent
    except Exception:
        logger.exception("could not send the push for job %s", job_id)
        db.rollback()
        return 0
