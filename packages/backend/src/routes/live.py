"""Push device registration and live job status (issue #20)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime

from ..api_models import UtcDatetime
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..errors import ApiError
from ..models import Device, ProcessingJob
from ..security import get_current_user, get_optional_user
from .jobs import get_job_token, load_job_for

devices_router = APIRouter(prefix="/devices")
events_router = APIRouter(prefix="/jobs")
logger = logging.getLogger(__name__)

TERMINAL = ("completed", "failed", "cancelled")


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------

class RegisterDeviceRequest(BaseModel):
    platform: Literal["ios", "android"]
    token: str = Field(min_length=8, max_length=512, description="APNs device token (ios) or FCM registration token (android)")
    app_version: Optional[str] = Field(None, max_length=32)


class DeviceResponse(BaseModel):
    id: UUID
    platform: str
    app_version: Optional[str] = None
    created_at: UtcDatetime
    last_seen_at: UtcDatetime

    class Config:
        from_attributes = True


@devices_router.post("", response_model=DeviceResponse)
def register_device(body: RegisterDeviceRequest, response: Response, user_id: UUID = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Register this phone for push. Idempotent: the same token returns the same device (200) and
    refreshes it. A token that was registered by another account (a shared phone, a new login) moves
    to this one, so the previous user stops getting this phone's notifications."""
    device = db.query(Device).filter(Device.token == body.token).first()
    if device is None:
        device = Device(user_id=user_id, platform=body.platform, token=body.token, app_version=body.app_version)
        db.add(device)
        response.status_code = status.HTTP_201_CREATED
    else:
        device.user_id = user_id
        device.platform = body.platform
        device.app_version = body.app_version or device.app_version
        device.last_seen_at = datetime.utcnow()
    db.commit()
    db.refresh(device)
    return device


@devices_router.get("", response_model=list[DeviceResponse])
def list_devices(user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Device).filter(Device.user_id == user_id).order_by(Device.created_at).all()


@devices_router.delete("/{device_id}", status_code=204)
def unregister_device(device_id: UUID, user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    """Stop pushing to this phone (sign out, notifications turned off)."""
    device = db.query(Device).filter(Device.id == device_id, Device.user_id == user_id).first()
    if device is None:
        raise ApiError(404, "not_found", "Device not found")
    db.delete(device)
    db.commit()


# ---------------------------------------------------------------------------
# Live status (Server-Sent Events)
# ---------------------------------------------------------------------------

def _snapshot(job_id: UUID) -> Optional[dict]:
    db = SessionLocal()
    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if job is None:
            return None
        return {
            "job_id": str(job.id),
            "status": job.status,
            "progress_percentage": job.progress_percentage or 0,
            "estimated_remaining_seconds": job.estimated_remaining_seconds,
            "error_message": job.error_message if job.status == "failed" else None,
            "result_available": bool(job.output_file_path) and job.status == "completed" and job.files_deleted_at is None,
        }
    finally:
        db.close()


def _sse(event: str, data: dict, event_id: int) -> str:
    return f"id: {event_id}\nevent: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@events_router.get(
    "/{job_id}/events",
    responses={200: {"description": "Server-Sent Events: `progress` while the job runs, then one of "
                                    "`completed`, `failed` or `cancelled`, after which the stream ends.",
                     "content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def job_events(
    job_id: UUID,
    request: Request,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Live job status. Sends the current state at once, a `progress` event whenever the status,
    percentage or ETA changes, then a final `completed`, `failed` or `cancelled` event and closes.
    Comment lines (`: keep-alive`) every 15 s keep proxies from closing an idle stream. Owners, or guests
    with X-Job-Token; anyone else gets 404 before the stream starts."""
    load_job_for(db, job_id, user_id, token)
    settings = get_settings()

    async def stream():
        started = time.monotonic()
        last_beat = started
        last = None
        n = 0
        yield "retry: 3000\n\n"
        while True:
            if await request.is_disconnected():
                return
            snap = await run_in_threadpool(_snapshot, job_id)
            if snap is None:  # job deleted while watching
                yield _sse("deleted", {"job_id": str(job_id)}, n + 1)
                return
            if snap != last:
                n += 1
                final = snap["status"] in TERMINAL
                yield _sse(snap["status"] if final else "progress", snap, n)
                last = snap
                if final:
                    return
            now = time.monotonic()
            if now - started > settings.sse_max_seconds:
                yield _sse("timeout", {"job_id": str(job_id)}, n + 1)
                return
            if now - last_beat > 15:
                yield ": keep-alive\n\n"
                last_beat = now
            await asyncio.sleep(settings.sse_poll_seconds)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
