"""Resumable, chunked uploads for mobile networks (issue #19).

    POST   /uploads                 declare the file (name, size, settings) -> upload id
    PATCH  /uploads/{id}            send bytes at `Upload-Offset` (raw body, any size up to the chunk limit)
    HEAD   /uploads/{id}            where did it stop?  -> Upload-Offset / Upload-Length headers
    GET    /uploads/{id}            same, as JSON
    POST   /uploads/{id}/complete   turn the finished upload into a job

After a dropped connection the client asks for the offset and continues from there. The
server writes bytes as they arrive and records exactly how many it has, so even a chunk
cut in half resumes at the right byte. Memory use is one network buffer, whatever the size.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.datastructures import UploadFile as StarletteUploadFile

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..models import ProcessingJob, UploadSession
from ..ratelimit import enforce_job_creation
from ..schemas import JobCreatedResponse
from ..utils import stored_input_filename
from ..security import get_optional_user
from ..scaling import compute_output_size
from .jobs import (_file_type, _validate_scale, check_plan_limits, check_plan_resolution, create_jobs,
                   get_job_token, hash_job_token)

router = APIRouter(prefix="/uploads")
logger = logging.getLogger(__name__)
READ_BLOCK = 1024 * 1024


class CreateUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=1024)
    size: int = Field(gt=0, description="Total file size in bytes")
    scale: int = 4
    denoise: int = Field(0, ge=0, le=100)
    sharpening: int = Field(0, ge=0, le=100)
    face_enhance_enabled: bool = False
    output_format: str = "png"
    source_width: Optional[int] = Field(None, ge=1, le=100000, description=(
        "Pixel size of the file, if the client knows it. With both, the output size and the plan limit are checked "
        "now instead of when the upload completes."))
    source_height: Optional[int] = Field(None, ge=1, le=100000)


class UploadStatus(BaseModel):
    upload_id: UUID
    filename: str
    size: int
    offset: int
    complete: bool  # all bytes received
    job_id: Optional[UUID] = None  # set once POST /complete made the job
    chunk_size: int  # largest body PATCH accepts
    expires_at: datetime
    access_token: Optional[str] = None  # guests only, returned once: send as X-Job-Token on every call


def upload_dir() -> Path:
    d = Path(get_settings().temp_dir) / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def part_path(session_id) -> Path:
    return upload_dir() / f"{session_id}.part"


def _status(session: UploadSession, token: Optional[str] = None) -> UploadStatus:
    return UploadStatus(
        upload_id=session.id, filename=session.filename, size=session.size, offset=session.offset,
        complete=session.offset >= session.size, job_id=session.job_id,
        chunk_size=get_settings().upload_chunk_max_mb * 1024 * 1024,
        expires_at=session.expires_at, access_token=token,
    )


def _load(db: Session, upload_id: UUID, user_id: Optional[UUID], token: Optional[str]) -> UploadSession:
    """The session if the caller owns it, otherwise 404 (like jobs)."""
    session = db.query(UploadSession).filter(UploadSession.id == upload_id).first()
    if session is None or session.expires_at < datetime.utcnow() and session.job_id is None:
        raise ApiError(404, "not_found", "Upload not found or expired")
    if session.user_id is not None:
        allowed = user_id is not None and user_id == session.user_id
    else:
        allowed = bool(token) and bool(session.token_hash) and secrets.compare_digest(hash_job_token(token), session.token_hash)
    if not allowed:
        raise ApiError(404, "not_found", "Upload not found or expired")
    return session


@router.post("", response_model=UploadStatus, status_code=201)
def create_upload(
    body: CreateUploadRequest,
    request: Request,
    user_id: Optional[UUID] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Declare a file before sending it. Checks type, size, scale and plan limits up front
    so a doomed upload fails now, not after gigabytes."""
    settings = get_settings()
    file_type, _ = _file_type(body.filename)
    if body.size > settings.max_file_size_mb * 1024 * 1024:
        raise ApiError(413, "file_too_large", f"The file is larger than the {settings.max_file_size_mb} MB limit",
                       max_mb=settings.max_file_size_mb)
    _validate_scale(file_type, body.scale)
    check_plan_limits(db, user_id, [file_type], body.scale)
    if body.source_width and body.source_height:
        out = compute_output_size(body.source_width, body.source_height, body.scale, even=file_type == "video")
        check_plan_resolution(db, user_id, file_type, out.width, out.height)

    token = token_hash = None
    if user_id is None:
        token = secrets.token_urlsafe(32)
        token_hash = hash_job_token(token)
    session = UploadSession(
        id=uuid4(), user_id=user_id, token_hash=token_hash, filename=stored_input_filename(body.filename), file_type=file_type,
        size=body.size, offset=0,
        params={"scale": body.scale, "denoise": body.denoise, "sharpening": body.sharpening,
                "face_enhance_enabled": body.face_enhance_enabled, "output_format": body.output_format},
        expires_at=datetime.utcnow() + timedelta(hours=settings.upload_session_ttl_hours),
    )
    db.add(session)
    db.commit()
    part_path(session.id).write_bytes(b"")
    return _status(session, token)


@router.head("/{upload_id}", status_code=200)
def upload_head(
    upload_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Where did the upload stop? Upload-Offset is the next byte the server expects."""
    s = _load(db, upload_id, user_id, token)
    return Response(status_code=200, headers={"Upload-Offset": str(s.offset), "Upload-Length": str(s.size),
                                              "Cache-Control": "no-store"})


@router.get("/{upload_id}", response_model=UploadStatus)
def upload_status(
    upload_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    return _status(_load(db, upload_id, user_id, token))


@router.patch("/{upload_id}", status_code=204)
async def upload_chunk(
    upload_id: UUID,
    request: Request,
    upload_offset: int = Header(..., alias="Upload-Offset", ge=0),
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Append the request body at Upload-Offset. The offset must equal the server's: otherwise
    409 offset_mismatch tells the client where to continue. Bytes are written as they arrive and
    counted, so a connection dropped mid-chunk keeps what arrived and resumes from there."""
    settings = get_settings()
    session = _load(db, upload_id, user_id, token)
    if session.job_id is not None:
        raise ApiError(409, "upload_completed", "This upload was already turned into a job")
    if upload_offset != session.offset:
        raise ApiError(409, "offset_mismatch", "Offset does not match the server's. Continue from details.offset.",
                       headers={"Upload-Offset": str(session.offset)}, offset=session.offset)

    chunk_limit = settings.upload_chunk_max_mb * 1024 * 1024
    declared = request.headers.get("content-length")
    if declared and int(declared) > chunk_limit:
        raise ApiError(413, "chunk_too_large", f"Send at most {settings.upload_chunk_max_mb} MB per request",
                       max_mb=settings.upload_chunk_max_mb)
    if declared and session.offset + int(declared) > session.size:
        raise ApiError(413, "upload_exceeds_size", "This chunk goes past the size declared for the upload",
                       size=session.size, offset=session.offset)

    path = part_path(session.id)
    start, size, session_id = session.offset, session.size, session.id  # read now: the commit below expires the ORM object
    written = 0
    f = await run_in_threadpool(_open_at, path, start)
    try:
        async for data in request.stream():
            if not data:
                continue
            if written + len(data) > chunk_limit or start + written + len(data) > size:
                raise ApiError(413, "upload_exceeds_size", "This chunk goes past the size declared for the upload",
                               size=size, offset=start + written)
            await run_in_threadpool(f.write, data)
            written += len(data)
    except ClientDisconnect:
        logger.info("upload %s: client disconnected after %d bytes of this chunk", session_id, written)
    finally:
        await run_in_threadpool(_close, f)
        # Record exactly what reached the disk, even when the chunk was cut short or refused
        updated = db.query(UploadSession).filter(
            UploadSession.id == session_id, UploadSession.offset == start
        ).update({UploadSession.offset: start + written, UploadSession.updated_at: datetime.utcnow()},
                 synchronize_session=False)
        db.commit()
    if not updated:
        raise ApiError(409, "offset_mismatch", "Another request changed this upload. Ask for the offset again.")
    return Response(status_code=204, headers={"Upload-Offset": str(start + written)})


def _open_at(path: Path, offset: int):
    f = open(path, "r+b" if path.exists() else "wb")
    f.truncate(offset)  # drop any bytes past the recorded offset (crash leftovers)
    f.seek(offset)
    return f


def _close(f) -> None:
    f.flush()
    f.close()


@router.post("/{upload_id}/complete", response_model=JobCreatedResponse)
def complete_upload(
    upload_id: UUID,
    request: Request,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key", max_length=200),
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Create the job from a fully uploaded file. Same checks and credit reservation as POST /jobs.
    Safe to repeat: a second call returns the job from the first. Guests keep using the upload's
    token for the job (it is not returned again)."""
    session = _load(db, upload_id, user_id, token)
    if session.job_id is not None:
        job = db.get(ProcessingJob, session.job_id)
        if job is not None:
            return JobCreatedResponse.from_job(job)
    if session.offset != session.size:
        raise ApiError(409, "upload_incomplete", "Not all bytes have arrived yet. Continue from details.offset.",
                       offset=session.offset, size=session.size)
    path = part_path(session.id)
    if not path.exists() or path.stat().st_size != session.size:
        raise ApiError(409, "upload_incomplete", "The stored upload is damaged. Start the upload again.",
                       offset=session.offset, size=session.size)

    enforce_job_creation(request, user_id, 1)
    p = session.params
    with open(path, "rb") as fh:
        upload = StarletteUploadFile(file=fh, filename=session.filename, size=session.size)
        jobs = create_jobs(db, user_id, [upload], p["scale"], p["denoise"], p["sharpening"],
                           p["face_enhance_enabled"], p["output_format"], idempotency_key,
                           guest_token_hash=session.token_hash if user_id is None else None)
    job = jobs[0]
    session.job_id = job.id
    db.commit()
    path.unlink(missing_ok=True)
    data = JobCreatedResponse.from_job(job)
    return data


def cleanup_expired_uploads(db: Session, now: Optional[datetime] = None) -> int:
    """Delete partial files and rows of uploads that expired unfinished, and rows of finished ones
    after their window. Returns how many sessions were removed."""
    now = now or datetime.utcnow()
    expired = db.query(UploadSession).filter(UploadSession.expires_at <= now).all()
    for s in expired:
        part_path(s.id).unlink(missing_ok=True)
        db.delete(s)
    db.commit()
    return len(expired)
