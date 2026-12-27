"""Signed, typed result URLs, thumbnails and previews (issue #21).

`GET /jobs/{id}/links` (signed-in owner, or a guest with X-Job-Token) returns short-lived
URLs. The URLs need no Authorization header, so a native player or share sheet can open
them; they expire and are bound to one job and one kind of file."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..utils import content_disposition
from ..db import get_db
from ..errors import ApiError
from ..media import make_preview, make_thumbnail, media_type_for, scratch_file
from ..models import ProcessingJob
from ..security import get_optional_user
from ..signing import sign_params, verify_params
from ..storage import get_storage
from .jobs import get_job_token, load_job_for

router = APIRouter(prefix="/jobs")
logger = logging.getLogger(__name__)


class ResultLinks(BaseModel):
    job_id: UUID
    filename: str
    content_type: str
    download_url: str  # the result file, inline (add &download=1 for an attachment)
    thumbnail_url: str  # JPEG, at most 480 px, for image and video results
    preview_url: str  # video: 5 s 480p mp4 clip; image: 1280 px JPEG
    expires_at: datetime
    expires_in: int  # seconds


def _base_url(request: Request) -> str:
    return (get_settings().public_base_url or str(request.base_url)).rstrip("/")


def _signed_url(request: Request, job_id: UUID, kind: str, route: str) -> str:
    return f"{_base_url(request)}/api/v1/jobs/{job_id}/{route}?{urlencode(sign_params(job_id, kind))}"


def _completed_job(db: Session, job_id: UUID) -> ProcessingJob:
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if job is None:
        raise ApiError(404, "not_found", "Job not found")
    if job.status == "completed" and job.files_deleted_at is not None:
        raise ApiError(410, "output_expired", "This result has expired and was deleted. Upload the file again to upscale it.",
                       status="expired")
    if job.status != "completed" or not job.output_file_path:
        raise ApiError(409, "job_not_completed", f"Job status is {job.status}, not completed", status=job.status)
    if not get_storage().exists(job.output_file_path):
        raise ApiError(410, "output_expired", "This result has expired and was deleted. Upload the file again to upscale it.",
                       status="expired")
    return job


@router.get("/{job_id}/links", response_model=ResultLinks)
def result_links(
    job_id: UUID,
    request: Request,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Short-lived signed URLs for the finished result, its thumbnail and its preview."""
    load_job_for(db, job_id, user_id, token)  # 404 unless the caller owns the job
    job = _completed_job(db, job_id)
    ttl = get_settings().signed_url_ttl_seconds
    filename = Path(job.output_file_path).name
    return ResultLinks(
        job_id=job.id,
        filename=filename,
        content_type=media_type_for(filename),
        download_url=_signed_url(request, job.id, "file", "file"),
        thumbnail_url=_signed_url(request, job.id, "thumbnail", "thumbnail"),
        preview_url=_signed_url(request, job.id, "preview", "preview"),
        expires_at=datetime.fromtimestamp(sign_params(job.id, "file")["exp"], tz=timezone.utc),
        expires_in=ttl,
    )


def _serve(storage, key: str, media_type: str, filename: str, disposition: str):
    headers = {"Content-Disposition": content_disposition(filename, disposition),
               "Cache-Control": "private, max-age=60"}
    local = storage.local_path(key)
    if local is not None:
        # FileResponse answers Range requests, which video players use to seek
        return FileResponse(path=local, media_type=media_type, headers=headers)
    headers["Content-Length"] = str(storage.size(key))
    return StreamingResponse(storage.iter_bytes(key), media_type=media_type, headers=headers)


@router.get("/{job_id}/file", responses={200: {"description": "The result file with its own media type",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}},
                        "video/*": {"schema": {"type": "string", "format": "binary"}}}}})
def signed_file(job_id: UUID, exp: Optional[int] = None, sig: Optional[str] = None,
                download: bool = Query(False), db: Session = Depends(get_db)):
    """The result, by signed URL. No Authorization header needed."""
    verify_params(job_id, "file", exp, sig)
    job = _completed_job(db, job_id)
    filename = Path(job.output_file_path).name
    return _serve(get_storage(), job.output_file_path, media_type_for(filename), filename,
                  "attachment" if download else "inline")


def _derived(job: ProcessingJob, name: str, builder, suffix: str):
    """Build a thumbnail/preview once, keep it in storage next to the job's files."""
    storage = get_storage()
    key = f"jobs/{job.id}/preview/{name}"
    media_type = None
    if not storage.exists(key):
        out = scratch_file(suffix)
        try:
            with storage.local_copy(job.output_file_path) as source:
                media_type = builder(source, out)
            storage.put_file(out, key)
        except Exception as e:
            logger.error("could not build %s for job %s: %s", name, job.id, e)
            raise ApiError(500, "preview_failed", "Could not create the preview")
        finally:
            out.unlink(missing_ok=True)
    return storage, key, media_type


@router.get("/{job_id}/thumbnail", responses={200: {"description": "JPEG thumbnail, at most 480 px",
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
def signed_thumbnail(job_id: UUID, exp: Optional[int] = None, sig: Optional[str] = None,
                     db: Session = Depends(get_db)):
    """JPEG thumbnail of an image or video result, by signed URL."""
    verify_params(job_id, "thumbnail", exp, sig)
    job = _completed_job(db, job_id)

    def build(source, out):
        make_thumbnail(source, out)
        return "image/jpeg"

    storage, key, _ = _derived(job, "thumbnail.jpg", build, ".jpg")
    return _serve(storage, key, "image/jpeg", f"{Path(job.output_file_path).stem}_thumb.jpg", "inline")


@router.get("/{job_id}/preview", responses={200: {"description": "Video: 5 s mp4 clip. Image: 1280 px JPEG",
            "content": {"video/mp4": {"schema": {"type": "string", "format": "binary"}},
                        "image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
def signed_preview(job_id: UUID, exp: Optional[int] = None, sig: Optional[str] = None,
                   db: Session = Depends(get_db)):
    """A short preview of the result, by signed URL (video clip or reduced image)."""
    verify_params(job_id, "preview", exp, sig)
    job = _completed_job(db, job_id)
    is_vid = media_type_for(job.output_file_path).startswith("video/")
    suffix = ".mp4" if is_vid else ".jpg"
    storage, key, _ = _derived(job, f"preview{suffix}", make_preview, suffix)
    return _serve(storage, key, "video/mp4" if is_vid else "image/jpeg",
                  f"{Path(job.output_file_path).stem}_preview{suffix}", "inline")
