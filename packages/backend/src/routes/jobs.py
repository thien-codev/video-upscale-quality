"""Processing job routes."""

import hashlib
import secrets

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Request, Form, Header, Query
from fastapi.responses import FileResponse, StreamingResponse
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote
import logging

from ..db import get_db
from ..errors import ApiError, ErrorResponse
from ..security import get_current_user, get_optional_user, safe_equal
from ..models import ProcessingJob, CreditWallet, CreditTransaction
from ..schemas import BatchJobsResponse, ProcessingJobResponse, JobCreatedResponse, JobPage, TransactionPage
from ..api_models import (utc_z, ACTIVE_JOB_STATUSES, CreditEstimateResponse, DeleteJobsResponse, SupportedScalesResponse, WalletResponse)
from ..media import media_type_for
from ..pagination import paginate, DEFAULT_LIMIT, MAX_LIMIT
from ..ratelimit import enforce_job_creation
from ..config import get_settings
from ..utils import (get_supported_scales as get_scales_for_type, get_target_resolution, get_resolution_suffix,
                     stored_input_filename, content_disposition)
from ..scaling import RESOLUTION_RANK, compute_output_size, resolution_label
from ..mediacheck import inspect_media
from ..credits import FACE_ENHANCE_AVAILABLE, calculate_job_credits, format_credits_breakdown
from ..storage import get_storage, input_key, job_prefix
from ..plans import get_user_plan
from ..ledger import get_wallet_for_update, refund_job
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..workers import process_image_upscale, process_video_upscale

router = APIRouter(prefix="/jobs")
settings = get_settings()
logger = logging.getLogger(__name__)


def delete_job_files(job: ProcessingJob) -> None:
    """Remove a job's input and output from storage (also legacy absolute paths)."""
    storage = get_storage()
    for key in (job.input_file_path, job.output_file_path):
        if key:
            storage.delete(key)
    storage.delete_prefix(job_prefix(job.id))


# Example source used to show what each scale gives (the real output depends on the uploaded file)
EXAMPLE_SOURCE = {"image": (640, 360), "video": (960, 540)}


@router.get("/supported-scales", response_model=SupportedScalesResponse)
async def get_supported_scales(file_type: str = Query(..., description="'image' or 'video'",
                                                       json_schema_extra={"enum": ["image", "video"]})):
    """Get supported upscaling scales for a file type.

    A scale is a true multiple of the source size (2x of 1920x1080 is 3840x2160), capped at 4K
    (3840x2160, or 2160x3840 for portrait); the real size is computed per file. `resolution` shows
    the result for an example source (640x360 image, 960x540 video).

    Returns:
        {"supported_scales": [2, 4], "options": [{scale: 2, label: "HD", resolution: "1280x720"}, ...]}
    """
    if file_type not in RESOLUTION_LABELS:
        raise HTTPException(status_code=400, detail="file_type must be 'image' or 'video'")
    width, height = EXAMPLE_SOURCE[file_type]
    options = []
    for scale in RESOLUTION_LABELS[file_type]:
        out = compute_output_size(width, height, scale, even=file_type == "video")
        options.append({"scale": scale, "label": resolution_label(out.width, out.height).upper(),
                        "resolution": f"{out.width}x{out.height}",
                        "output_width": out.width, "output_height": out.height})
    return {"supported_scales": list(RESOLUTION_LABELS[file_type]), "options": options}


# Accepted scales per file type (the value is the nominal name; the real output size comes from scaling.py)
RESOLUTION_LABELS = {
    "image": {2: "hd", 4: "2k", 8: "8k"},
    "video": {2: "1080p", 3: "2k", 4: "4k"},
}
# Guests may only make results up to this size
ANONYMOUS_MAX_RESOLUTION = "1080p"
ACTIVE_STATUSES = ACTIVE_JOB_STATUSES
# Anonymous users may only make the smallest output of each type
ANONYMOUS_SCALES = {"image": {2}, "video": {2}}


def _limit_error(status_code: int, code: str, message: str, **extra) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})


def new_job_token() -> tuple[str, str]:
    """A guest access token (256 random bits) and the hash that is stored for it."""
    token = secrets.token_urlsafe(32)
    return token, hash_job_token(token)


def hash_job_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_job_token(x_job_token: Optional[str] = Header(None, alias="X-Job-Token")) -> Optional[str]:
    return x_job_token


def load_job_for(db: Session, job_id: UUID, user_id: Optional[UUID], token: Optional[str]) -> ProcessingJob:
    """The job if the caller may see it, otherwise 404 (never 403, so ids can't be probed).

    Account jobs: the owner only. Guest jobs (no owner): the holder of the job's access token."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.user_id is not None:
        allowed = user_id is not None and job.user_id == user_id
    else:
        allowed = bool(token) and bool(job.access_token_hash) and safe_equal(hash_job_token(token), job.access_token_hash)
    if not allowed:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _file_type(filename: Optional[str]) -> tuple[str, str]:
    if not filename:
        raise ApiError(400, "filename_required", "Filename required")
    ext = Path(filename).suffix.lower().strip('.')
    if ext in settings.allowed_image_formats:
        return "image", "image_upscale"
    if ext in settings.allowed_video_formats:
        return "video", "video_upscale"
    raise ApiError(400, "unsupported_format", f"Unsupported file format: {ext}", format=ext)


OUTPUT_FORMATS = {
    "image": ("png", "jpg", "jpeg", "webp"),
    "video": ("mp4", "webm", "mov"),
}
DEFAULT_OUTPUT_FORMAT = {"image": "png", "video": "mp4"}


def _output_format_for(file_type: str, requested: Optional[str], filename: str) -> str:
    """Pick an output format that fits the file type. A batch or a client may send one
    format for every file (the form default is png), so a video never gets an image
    format: fall back to the input's own extension, then to the type's default."""
    requested = (requested or "").lower().lstrip(".")
    if requested in OUTPUT_FORMATS[file_type]:
        return requested
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext in OUTPUT_FORMATS[file_type]:
        return ext
    return DEFAULT_OUTPUT_FORMAT[file_type]


def _validate_scale(file_type: str, scale: int) -> None:
    if scale not in RESOLUTION_LABELS[file_type]:
        detail = "Scale must be 2 (1080p), 3 (2K), or 4 (4K)" if file_type == "video" else "Scale must be 2 (HD), 4 (2K), or 8 (8K)"
        raise ApiError(400, "invalid_scale", detail, scale=scale)


def check_plan_resolution(db: Session, user_id: Optional[UUID], file_type: str, width: int, height: int) -> None:
    """The plan decides by the real output size (see scaling.py), not by the scale name:
    free users may make results up to 2K, so 2x of a small clip is fine and 2x of a 1080p clip is not."""
    wanted = resolution_label(width, height)
    if not user_id:
        if RESOLUTION_RANK[wanted] > RESOLUTION_RANK[ANONYMOUS_MAX_RESOLUTION]:
            raise _limit_error(401, "login_required", f"{wanted.upper()} output ({width}x{height}) requires signing in")
        return
    plan = get_user_plan(db, user_id)
    allowed = plan.max_image_resolution if file_type == "image" else plan.max_video_resolution
    if RESOLUTION_RANK[wanted] > RESOLUTION_RANK.get(allowed, 0):
        raise _limit_error(
            403, "plan_resolution_limit",
            f"The result would be {width}x{height} ({wanted.upper()}), which is not included in the {plan.name} "
            f"plan (max {allowed.upper()}). Upgrade to use it, or choose a lower scale.",
            plan=plan.name, requested=wanted, max_allowed=allowed, output_width=width, output_height=height,
        )


def check_plan_limits(db: Session, user_id: Optional[UUID], file_types: list[str], scale: int) -> None:
    """Enforce what is known before the files are read: guest scale, files per request and
    concurrent jobs. The output resolution is checked per file by check_plan_resolution once its
    real size is known.

    Raises 401 (anonymous asking for more than the free tier), 403 (batch size above the plan)
    or 429 (too many active jobs)."""
    if not user_id:
        for ft in file_types:
            if scale not in ANONYMOUS_SCALES[ft]:
                raise _limit_error(401, "login_required",
                                   f"{RESOLUTION_LABELS[ft][scale].upper()} output requires signing in")
        if len(file_types) > 1:
            raise _limit_error(401, "login_required", "Batch upload requires signing in")
        return

    plan = get_user_plan(db, user_id)

    if len(file_types) > plan.batch_size_limit:
        raise _limit_error(
            403, "plan_batch_limit",
            f"The {plan.name} plan allows {plan.batch_size_limit} file(s) per upload; you sent {len(file_types)}.",
            plan=plan.name, limit=plan.batch_size_limit,
        )

    limit = min(plan.concurrent_jobs, settings.max_concurrent_jobs)
    # Serialise this user's uploads: the wallet row lock is held until commit, so two
    # simultaneous uploads cannot both count the same free slot (no-op on SQLite)
    get_wallet_for_update(db, user_id)
    active = db.query(ProcessingJob).filter(
        ProcessingJob.user_id == user_id, ProcessingJob.status.in_(ACTIVE_STATUSES)
    ).count()
    if active + len(file_types) > limit:
        raise _limit_error(
            429, "concurrent_job_limit",
            f"You have {active} job(s) running; the {plan.name} plan allows {limit} at a time. Wait for one to finish or cancel it.",
            plan=plan.name, limit=limit, active=active,
        )


def _job_settings(scale: int, denoise: int, sharpening: int, output_format: str, file_type: str,
                  source=None, output=None) -> dict:
    # Denoise slider (0-100) -> strength (1.0 keeps detail, 0.0 max denoise)
    cfg = {
        "scale": scale,
        # Fixed nominal target when the real size is unknown (older jobs); see output_width/height otherwise
        "target_resolution": get_target_resolution(scale, file_type),
        "denoise_strength": 1.0 - (denoise / 100.0),
        "sharpening": sharpening,
        "output_format": output_format.lower(),
    }
    if source is not None and output is not None:
        cfg.update({
            "source_width": source.width, "source_height": source.height,
            "output_width": output.width, "output_height": output.height,
            "effective_scale": output.effective_scale,
            "target_resolution": f"{output.width}x{output.height}",
        })
    return cfg


def _reserve_credits(db: Session, user_id: UUID, job: ProcessingJob, file_size_mb: float, scale: int) -> None:
    """Debit the wallet for a job and write the 'reserve' ledger row. Raises 402."""
    wallet = get_wallet_for_update(db, user_id)
    needed = round(job.credits_reserved, 2)
    if wallet.total_credits < needed:
        raise _limit_error(402, "insufficient_credits",
                           f"Insufficient credits. You have {wallet.total_credits}, but need {needed} for this operation.",
                           available=wallet.total_credits, required=needed)
    before = wallet.total_credits
    from_sub = round(min(wallet.subscription_credits, needed), 2)
    from_purchased = round(needed - from_sub, 2)
    wallet.subscription_credits = round(wallet.subscription_credits - from_sub, 2)
    wallet.purchased_credits = round(max(0.0, wallet.purchased_credits - from_purchased), 2)
    # Remember which bucket paid, so a refund goes back to the same one
    job.config = {**(job.config or {}), "credit_split": {"subscription": from_sub, "purchased": from_purchased}}
    db.add(CreditTransaction(
        user_id=user_id,
        job_id=job.id,
        transaction_type="reserve",
        credit_amount=-needed,
        balance_before=before,
        balance_after=wallet.total_credits,
        description=f"{job.job_type}: {file_size_mb:.2f}MB, {scale:g}x scale",
    ))


def _queue(job: ProcessingJob) -> None:
    task = process_video_upscale if job.job_type == "video_upscale" else process_image_upscale
    # The Celery task id is the job id, so cancel can revoke it without a lookup
    task.apply_async(args=[str(job.id)], task_id=str(job.id))
    logger.info(f"Queued {job.job_type} job: {job.id}")


def _revoke_task(job_id: UUID) -> None:
    """Drop a queued task so a worker never starts it. A running task stops by
    itself: the worker sees the cancelled status and kills its subprocess."""
    try:
        from ..celery_app import celery_app
        celery_app.control.revoke(str(job_id))
    except Exception as e:
        logger.warning(f"Could not revoke task {job_id}: {e}")


def create_jobs(
    db: Session,
    user_id: Optional[UUID],
    files: list[UploadFile],
    scale: int,
    denoise: int,
    sharpening: int,
    face_enhance_enabled: bool,
    output_format: str,
    idempotency_key: Optional[str] = None,
    guest_token_hash: Optional[str] = None,
) -> list[ProcessingJob]:
    """Validate, check plan limits and credits, store the uploads and queue one
    job per file. All-or-nothing: if any file can't be accepted, nothing is kept.

    With an Idempotency-Key (signed-in users only), a repeat of the same request
    returns the jobs it already created: nothing is stored, queued or charged twice."""
    keys = [f"{idempotency_key}:{i}" for i in range(len(files))] if (user_id and idempotency_key) else None
    if keys:
        existing = {j.idempotency_key: j for j in db.query(ProcessingJob).filter(
            ProcessingJob.user_id == user_id, ProcessingJob.idempotency_key.in_(keys)).all()}
        if len(existing) == len(keys):
            return [existing[k] for k in keys]
        if existing:
            raise _limit_error(409, "idempotency_conflict",
                               "This Idempotency-Key was used for a different upload. Use a new key.")
    if face_enhance_enabled and not FACE_ENHANCE_AVAILABLE:
        # Not implemented by any processor yet: ignore the flag, never charge for it
        logger.info("face_enhance requested but not available; ignored and not charged")
        face_enhance_enabled = False
    types = [_file_type(f.filename) for f in files]
    for file_type, _ in types:
        _validate_scale(file_type, scale)
    check_plan_limits(db, user_id, [t for t, _ in types], scale)

    storage = get_storage()
    retention_until = datetime.utcnow() + timedelta(hours=settings.file_retention_hours)
    jobs: list[ProcessingJob] = []
    stored_ids: list[UUID] = []  # every upload written to storage, for cleanup on failure
    try:
        for file, (file_type, job_type) in zip(files, types):
            job_id = uuid4()
            file.file.seek(0, 2)
            size_bytes = file.file.tell()
            size_mb = size_bytes / (1024 * 1024)
            file.file.seek(0)
            if size_bytes > settings.max_file_size_mb * 1024 * 1024:
                raise ApiError(413, "file_too_large", f"{file.filename} is larger than the {settings.max_file_size_mb} MB limit",
                               max_mb=settings.max_file_size_mb)
            if size_bytes == 0:
                raise ApiError(400, "empty_file", f"{file.filename} is empty (0 bytes)", filename=file.filename)
            key = input_key(job_id, file.filename)
            stored_ids.append(job_id)
            storage.save_fileobj(file.file, key)

            # Look inside the file before anything is charged: junk gets a clear 400 here, not a
            # failed job later. The inspection also gives the real size, which sets the output size.
            with storage.local_copy(key) as stored_path:
                source = inspect_media(stored_path, file_type)
            output = compute_output_size(source.width, source.height, scale, even=file_type == "video")
            check_plan_resolution(db, user_id, file_type, output.width, output.height)

            credits = calculate_job_credits(
                file_size_mb=size_mb,
                scale=output.effective_scale,
                file_type=file_type,
                denoise_enabled=denoise > 0,
                sharpening_enabled=sharpening > 0,
                face_enhance_enabled=face_enhance_enabled,
            )
            token = None
            token_hash = None
            if user_id is None:
                if guest_token_hash:
                    token_hash = guest_token_hash  # the upload session's token also opens its job
                else:
                    token, token_hash = new_job_token()
            job = ProcessingJob(
                id=job_id,
                user_id=user_id,
                idempotency_key=keys[len(jobs)] if keys else None,
                access_token_hash=token_hash,
                job_type=job_type,
                status="pending",
                input_filename=stored_input_filename(file.filename),
                input_file_type=file_type,
                input_file_path=key,
                config=_job_settings(scale, denoise, sharpening,
                                     _output_format_for(file_type, output_format, file.filename), file_type,
                                     source=source, output=output),
                selected_enhancements={"denoise": denoise > 0, "face_enhance": face_enhance_enabled},
                credits_reserved=credits if user_id else 0.0,
                retention_until=retention_until,
            )
            db.add(job)
            db.flush()
            if user_id and job.credits_reserved > 0:
                _reserve_credits(db, user_id, job, size_mb, output.effective_scale)
            job.guest_token = token  # returned once, to the creator; never stored
            jobs.append(job)
            logger.info(f"Accepted {job_type}: {file.filename} ({size_mb:.2f}MB, {scale}x, {job.credits_reserved} credits)")
        db.commit()
    except Exception as e:
        db.rollback()
        for stored_id in stored_ids:
            try:
                storage.delete_prefix(job_prefix(stored_id))
            except Exception:
                pass
        if keys and isinstance(e, IntegrityError):
            # A concurrent retry with the same key won the race: return its jobs
            winners = {j.idempotency_key: j for j in db.query(ProcessingJob).filter(
                ProcessingJob.user_id == user_id, ProcessingJob.idempotency_key.in_(keys)).all()}
            if len(winners) == len(keys):
                return [winners[k] for k in keys]
        raise

    for index, job in enumerate(jobs):
        try:
            _queue(job)
        except Exception as e:
            # R2: this file and every later one were charged but will never run. Fail and refund them
            # all now, so no pending, charged job is left behind. Earlier files were queued and run.
            logger.error(f"Failed to queue job {job.id}: {e}")
            queued_ids = [str(j.id) for j in jobs[:index]]
            for unqueued in jobs[index:]:
                unqueued.status = "failed"
                unqueued.error_message = "Failed to queue processing job"
                unqueued.completed_at = datetime.utcnow()
                refund_job(db, unqueued, "could not queue the job")
            db.commit()
            raise ApiError(503, "queue_unavailable", "Failed to queue job. Your credits were returned; please try again.",
                           failed_job_ids=[str(j.id) for j in jobs[index:]], queued_job_ids=queued_ids)
    for job in jobs:
        token = getattr(job, "guest_token", None)
        db.refresh(job)
        job.guest_token = token
    return jobs


def _created(job: ProcessingJob) -> JobCreatedResponse:
    data = JobCreatedResponse.from_job(job)
    data.access_token = getattr(job, "guest_token", None)
    return data


@router.post("", response_model=JobCreatedResponse)
def create_job(
    request: Request,
    file: UploadFile = File(...),
    scale: int = Form(4),
    denoise: int = Form(0, ge=0, le=100),  # 0-100 slider value
    sharpening: int = Form(0, ge=0, le=100),  # 0-100 slider value
    face_enhance_enabled: bool = Form(False),
    output_format: str = Form("png"),  # png, jpg, webp for images; mp4, webm, mov for videos
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key", max_length=200),
    user_id: Optional[UUID] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """
    Create an upscaling job.

    Guests get an `access_token` in the response: keep it, and send it as the
    X-Job-Token header to read, download or cancel the job.

    Signed-in clients should send an Idempotency-Key header (any unique string, e.g. a UUID per
    click, reused when the same request is retried). Repeating the request with the same key returns
    the same job(s) without a second upload or charge; a different upload under the same key is a
    409 idempotency_conflict.

    The result is source size x scale (a true multiple, e.g. 2x of 1280x720 is 2560x1440), capped at
    4K (3840x2160, mirrored for portrait). A source that already reaches the cap gets a 400
    source_too_large_for_scale. Empty, damaged or renamed files get a 400 (empty_file, invalid_image,
    invalid_video, no_video_stream) before any credit is charged.

    - Anonymous: HD image / 1080p video only
    - Signed in: limited by the plan (max resolution, concurrent jobs) and credits

    Errors carry a code: login_required (401), insufficient_credits (402),
    plan_resolution_limit (403), concurrent_job_limit (429).
    """
    logger.info(f"Job creation: scale={scale}, denoise={denoise}, sharpening={sharpening}, user_id={user_id}")
    enforce_job_creation(request, user_id, 1)
    try:
        return _created(create_jobs(db, user_id, [file], scale, denoise, sharpening, face_enhance_enabled, output_format,
                                    idempotency_key)[0])
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating job: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create job")


@router.post("/batch", response_model=BatchJobsResponse)
def create_batch(
    request: Request,
    files: list[UploadFile] = File(..., description="One or more files; one job is created per file"),
    scale: int = Form(4),
    denoise: int = Form(0, ge=0, le=100),
    sharpening: int = Form(0, ge=0, le=100),
    face_enhance_enabled: bool = Form(False),
    output_format: str = Form("png"),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key", max_length=200),
    user_id: Optional[UUID] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """
    Upload several files with the same settings. Returns one job per file.

    The number of files is limited by the plan's batch_size_limit (free: 1)
    -> 403 plan_batch_limit. Concurrent job, resolution and credit limits
    apply to the whole batch; if any file is rejected, no job is created.
    """
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required")
    logger.info(f"Batch creation: {len(files)} file(s), scale={scale}, user_id={user_id}")
    enforce_job_creation(request, user_id, len(files))
    try:
        jobs = create_jobs(db, user_id, files, scale, denoise, sharpening, face_enhance_enabled, output_format,
                           idempotency_key)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating batch: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create jobs")
    return {"count": len(jobs), "jobs": [_created(j) for j in jobs]}


@router.get("/{job_id}", response_model=ProcessingJobResponse)
async def get_job_status(
    job_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Get job status and progress. Owners (account jobs) or guests with the job's X-Job-Token only; otherwise 404."""
    job = load_job_for(db, job_id, user_id, token)
    return ProcessingJobResponse.from_job(job)


@router.get("", response_model=JobPage)
async def list_jobs(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: Optional[str] = None,
):
    """List the user's jobs, newest first, one page at a time: pass next_cursor back as `cursor`."""
    items, next_cursor = paginate(
        db.query(ProcessingJob).filter(ProcessingJob.user_id == user_id), ProcessingJob, cursor, limit)
    return {"items": [ProcessingJobResponse.from_job(j) for j in items], "next_cursor": next_cursor}


def _stop_active_job(db: Session, job: ProcessingJob, reason: str) -> bool:
    """Atomically move an active job to cancelled and refund its reserved credits once.
    Returns False if the job was no longer active. The caller commits."""
    changed = db.query(ProcessingJob).filter(
        ProcessingJob.id == job.id, ProcessingJob.status.in_(ACTIVE_STATUSES)
    ).update({
        ProcessingJob.status: "cancelled",
        ProcessingJob.completed_at: datetime.utcnow(),
        ProcessingJob.estimated_remaining_seconds: None,
    }, synchronize_session=False)
    if not changed:
        return False
    db.refresh(job)
    refund_job(db, job, reason)
    return True


GUEST_JOB_RESPONSES = {
    404: {"model": ErrorResponse, "description": "No such job, or the caller may not see it: an account job needs its "
          "owner's Bearer token, a guest job needs its X-Job-Token. Never 403, so ids cannot be probed."},
}


@router.post("/{job_id}/cancel", status_code=204, responses={
    **GUEST_JOB_RESPONSES,
    409: {"model": ErrorResponse, "description": "job_not_cancellable: the job is already completed or failed. "
          "Cancelling a cancelled job is a 204 and refunds nothing twice."}})
async def cancel_job(
    job_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Cancel a pending or processing job.

    The job is marked cancelled and its reserved credits are refunded (once,
    with a 'refund' ledger row). A queued task is revoked; a running worker
    notices within about a second and kills the script and its ffmpeg."""
    job = load_job_for(db, job_id, user_id, token)

    # Atomic: only one of cancel / completion / failure can move the job out of an active state
    if not _stop_active_job(db, job, "job cancelled"):
        db.rollback()
        db.refresh(job)
        if job.status == "cancelled":
            return  # already cancelled: nothing more to do, no second refund
        raise ApiError(409, "job_not_cancellable", "Cannot cancel completed or failed jobs", status=job.status)

    db.commit()
    _revoke_task(job.id)
    logger.info(f"Job {job_id} cancelled by user {user_id}")


@router.delete("/{job_id}", status_code=204)
async def delete_job(
    job_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Delete a job and its files. A job that has not finished is cancelled first and its
    reserved credits are refunded (once, with a 'refund' ledger row)."""
    job = load_job_for(db, job_id, user_id, token)
    was_active = _stop_active_job(db, job, "job deleted before it finished")

    # Delete files
    try:
        delete_job_files(job)
    except Exception as e:
        logger.error(f"Failed to delete files for job {job_id}: {e}")

    # Delete from database (keep the credit ledger rows, unlinked from the job)
    db.query(CreditTransaction).filter(CreditTransaction.job_id == job.id).update({CreditTransaction.job_id: None})
    db.delete(job)
    db.commit()
    if was_active:
        _revoke_task(job_id)


@router.delete("", status_code=200, response_model=DeleteJobsResponse)
async def delete_all_jobs(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete all jobs for the current user and their files."""
    jobs = db.query(ProcessingJob).filter(ProcessingJob.user_id == user_id).all()

    deleted_count = 0
    revoked: list[UUID] = []
    for job in jobs:
        try:
            if _stop_active_job(db, job, "job deleted before it finished"):
                revoked.append(job.id)
            delete_job_files(job)
            db.query(CreditTransaction).filter(CreditTransaction.job_id == job.id).update({CreditTransaction.job_id: None})
            db.delete(job)
            deleted_count += 1
        except Exception as e:
            logger.error(f"Failed to delete job {job.id}: {e}")
            continue

    db.commit()
    for jid in revoked:
        _revoke_task(jid)
    return {"deleted_count": deleted_count, "message": f"Deleted {deleted_count} job(s)"}


RESULT_FILE_RESPONSE = {
    200: {
        "description": "The result file, with the media type of its format (image/png, video/mp4, ...)",
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    }
}


@router.get("/{job_id}/download", responses={
    **RESULT_FILE_RESPONSE,
    **GUEST_JOB_RESPONSES,
    400: {"model": ErrorResponse, "description": "job_not_completed: the job has no result yet (see status in the details)"},
    410: {"model": ErrorResponse, "description": "output_expired: the result was deleted after the retention period "
          "(the job shows status 'expired')"}})
async def download_result(
    job_id: UUID,
    user_id: Optional[UUID] = Depends(get_optional_user),
    token: Optional[str] = Depends(get_job_token),
    db: Session = Depends(get_db),
):
    """Download the upscaled result. Owners, or guests with the job's X-Job-Token."""
    job = load_job_for(db, job_id, user_id, token)

    if job.status != "completed":
        raise ApiError(400, "job_not_completed", f"Job status is {job.status}, not completed", status=job.status)

    expired = ApiError(410, "output_expired",
                       "This result has expired and was deleted. Upload the file again to upscale it.", status="expired")
    if job.files_deleted_at is not None:
        raise expired
    if not job.output_file_path:
        raise HTTPException(status_code=404, detail="Output file not found")

    storage = get_storage()
    key = job.output_file_path
    if not storage.exists(key):
        raise expired

    # ASCII fallback plus RFC 5987 filename* for any characters
    filename = Path(key).name
    headers = {"Content-Disposition": content_disposition(filename)}

    local_path = storage.local_path(key)
    if local_path is not None:
        return FileResponse(path=local_path, media_type=media_type_for(filename), filename=filename, headers=headers)

    # Remote object storage: stream through the API so the browser never needs
    # direct access to the bucket
    headers["Content-Length"] = str(storage.size(key))
    return StreamingResponse(storage.iter_bytes(key), media_type=media_type_for(filename), headers=headers)


@router.get("/credits/wallet", response_model=WalletResponse)
async def get_user_credits(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get user's credit wallet balance. Requires authentication."""
    wallet = db.query(CreditWallet).filter(CreditWallet.user_id == user_id).first()
    if not wallet:
        wallet = CreditWallet(user_id=user_id, subscription_credits=0.0, purchased_credits=0.0)
        db.add(wallet)
        db.commit()
        db.refresh(wallet)

    return {
        "subscription_credits": wallet.subscription_credits,
        "purchased_credits": wallet.purchased_credits,
        "total_credits": wallet.total_credits,
    }


@router.post("/credits/estimate", response_model=CreditEstimateResponse)
async def estimate_credits(
    file_size_mb: float = Form(..., ge=0),
    scale: int = Form(4),
    file_type: Literal["image", "video"] = Form("image"),
    denoise: int = Form(0, ge=0, le=100),
    sharpening: int = Form(0, ge=0, le=100),
    face_enhance: bool = Form(False),
    source_width: Optional[int] = Form(None, ge=1, le=100000, description="Width of the file in pixels (optional)"),
    source_height: Optional[int] = Form(None, ge=1, le=100000, description="Height of the file in pixels (optional)"),
):
    """Estimate credits required for an upscaling job. No authentication needed.

    Send source_width and source_height to price the real result (source x scale, capped at 4K);
    the response then carries output_width, output_height, effective_scale and output_label, and a
    source that already reaches the cap gets the same 400 source_too_large_for_scale as an upload.
    Without them the nominal scale is priced and the output fields are null."""
    _validate_scale(file_type, scale)
    if (source_width is None) != (source_height is None):
        raise ApiError(400, "invalid_dimensions", "Send both source_width and source_height, or neither")
    output = None
    priced_scale: float = scale
    if source_width and source_height:
        output = compute_output_size(source_width, source_height, scale, even=file_type == "video")
        priced_scale = output.effective_scale

    denoise_enabled = denoise > 0
    sharpening_enabled = sharpening > 0
    common = dict(file_size_mb=file_size_mb, scale=priced_scale, file_type=file_type,
                  denoise_enabled=denoise_enabled, sharpening_enabled=sharpening_enabled,
                  face_enhance_enabled=face_enhance)
    credits_required = calculate_job_credits(**common)
    breakdown = format_credits_breakdown(**common)

    return {
        "credits_required": credits_required,
        "breakdown": breakdown["breakdown"],
        "output_width": output.width if output else None,
        "output_height": output.height if output else None,
        "effective_scale": output.effective_scale if output else None,
        "output_label": resolution_label(output.width, output.height) if output else None,
    }


@router.get("/credits/transactions", response_model=TransactionPage)
async def get_credit_transactions(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: Optional[str] = None,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The user's credit transactions, newest first, one page at a time (pass next_cursor as `cursor`)."""
    items, next_cursor = paginate(
        db.query(CreditTransaction).filter(CreditTransaction.user_id == user_id), CreditTransaction, cursor, limit)
    return {
        "items": [
            {
                "id": str(t.id),
                "type": t.transaction_type,
                "amount": t.credit_amount,
                "description": t.description,
                "created_at": utc_z(t.created_at),
            }
            for t in items
        ],
        "next_cursor": next_cursor,
    }
