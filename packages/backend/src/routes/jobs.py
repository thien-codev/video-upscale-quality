"""Processing job routes."""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Request, Form
from fastapi.responses import FileResponse
from uuid import UUID
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import quote
import logging

from ..db import get_db
from ..security import get_current_user
from ..models import ProcessingJob
from ..schemas import ProcessingJobResponse
from ..config import get_settings
from ..utils import get_supported_scales as get_scales_for_type, get_target_resolution, get_resolution_suffix
from sqlalchemy.orm import Session
from ..workers import process_image_upscale, process_video_upscale

router = APIRouter(prefix="/jobs")
settings = get_settings()
logger = logging.getLogger(__name__)


@router.get("/supported-scales")
async def get_supported_scales(file_type: str):
    """Get supported upscaling scales for a file type.

    Args:
        file_type: "image" or "video"

    Returns:
        {"supported_scales": [2, 4], "options": [{scale: 2, label: "HD", resolution: "1280x720"}, ...]}
    """
    if file_type == "image":
        scales = [2, 4, 8]
        options = [
            {"scale": 2, "label": "HD", "resolution": "1280x720"},
            {"scale": 4, "label": "2K", "resolution": "2560x1440"},
            {"scale": 8, "label": "8K", "resolution": "10240x5760"},
        ]
    elif file_type == "video":
        scales = [2, 3, 4]
        options = [
            {"scale": 2, "label": "1080p", "resolution": "1920x1080"},
            {"scale": 3, "label": "2K", "resolution": "2560x1440"},
            {"scale": 4, "label": "4K", "resolution": "3840x2160"},
        ]
    else:
        raise HTTPException(status_code=400, detail="file_type must be 'image' or 'video'")

    return {
        "supported_scales": scales,
        "options": options,
    }


@router.post("", response_model=ProcessingJobResponse)
async def create_job(
    request: Request,
    file: UploadFile = File(...),
    scale: int = Form(4),
    denoise: int = Form(0),  # 0-100 slider value
    sharpening: int = Form(0),  # 0-100 slider value
    face_enhance_enabled: bool = Form(False),
    db: Session = Depends(get_db),
):
    """
    Create upscaling job.

    - **Free tier** (scale=2/HD): No authentication required
    - **Pro tier** (scale=4/2K, scale=8/4K): Requires login
    """

    # Try to get current user (optional)
    user_id: Optional[UUID] = None
    auth_header = request.headers.get("authorization")

    logger.info(f"Job creation: scale={scale}, denoise={denoise}, sharpening={sharpening}, auth_header={'YES' if auth_header else 'NO'}")

    if auth_header:
        try:
            from ..security import verify_token
            scheme, credentials_str = auth_header.split(" ", 1)
            if scheme.lower() == "bearer":
                token_data = verify_token(credentials_str)
                user_id = token_data["user_id"]
                logger.info(f"Auth verified: user_id={user_id}")
        except Exception as e:
            logger.warning(f"Auth failed: {e}")
            pass  # Continue without auth

    # Check Pro tier requirement
    if scale in [4, 8] and not user_id:
        logger.warning(f"Pro tier requested without auth (scale={scale})")
        raise HTTPException(
            status_code=401,
            detail="Pro features (2K/4K) require authentication"
        )

    logger.info(f"Request accepted: scale={scale}, user_id={user_id}")

    # Validate file
    if file.filename is None:
        raise HTTPException(status_code=400, detail="Filename required")

    file_ext = Path(file.filename).suffix.lower().strip('.')

    # Determine file type
    if file_ext in settings.allowed_image_formats:
        file_type = "image"
        job_type = "image_upscale"
    elif file_ext in settings.allowed_video_formats:
        file_type = "video"
        job_type = "video_upscale"
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format: {file_ext}"
        )

    # Validate scale based on file type
    if file_type == "video":
        allowed_scales = [2, 3, 4]
    else:
        allowed_scales = [2, 4, 8]

    if scale not in allowed_scales:
        detail = "Scale must be 2 (1080p), 3 (2K), or 4 (4K)" if file_type == "video" else "Scale must be 2 (HD), 4 (2K), or 8 (8K)"
        raise HTTPException(status_code=400, detail=detail)

    try:
        # Create job directory
        job_dir = Path(settings.temp_dir)
        job_dir.mkdir(parents=True, exist_ok=True)

        # Save uploaded file
        input_file_path = job_dir / f"job_temp_{file.filename}"
        with open(input_file_path, "wb") as f:
            f.write(await file.read())

        # Calculate retention time
        retention_until = datetime.utcnow() + timedelta(hours=settings.file_retention_hours)

        # Map resolution to scale factor
        # Images: 2 (HD), 4 (2K), 8 (8K = 4x + 2x)
        # Videos: 2 (1080p), 3 (2K), 4 (4K)
        resolution_map = {
            2: 2,  # HD/1080p: 2x
            3: 3,  # 2K: AI 2x + Lanczos (video only)
            4: 4,  # 2K/4K: 4x
            8: 8,  # 8K: 4x + 2x (image only)
        }

        # Create job record
        # Convert denoise slider (0-100) to strength (0.0-1.0)
        # Scale: 0=max denoise, 100=no denoise, so invert: 100-x/100
        denoise_strength = 1.0 - (denoise / 100.0)
        logger.info(f"Denoise slider: {denoise} → strength: {denoise_strength:.2f}")
        logger.info(f"Sharpening slider: {sharpening}")

        job = ProcessingJob(
            user_id=user_id,
            job_type=job_type,
            status="pending",
            input_filename=file.filename,
            input_file_type=file_type,
            input_file_path=str(input_file_path),
            config={
                "scale": resolution_map.get(scale, 4),
                "target_resolution": {2: "1280x720", 3: "2560x1440", 4: "2560x1440"}.get(scale, "2560x1440"),
                "denoise_strength": denoise_strength,
                "sharpening": sharpening,
            },
            selected_enhancements={
                "denoise": denoise > 0,
                "face_enhance": face_enhance_enabled,
            },
            credits_reserved=0.0,
            retention_until=retention_until,
        )

        db.add(job)
        db.commit()
        db.refresh(job)

        # Queue to Celery worker
        try:
            if job_type == "image_upscale":
                process_image_upscale.delay(str(job.id))
            elif job_type == "video_upscale":
                process_video_upscale.delay(str(job.id))

            logger.info(f"Queued {job_type} job: {job.id}")
        except Exception as e:
            logger.error(f"Failed to queue job: {e}")
            job.status = "failed"
            job.error_message = "Failed to queue processing job"
            db.commit()
            raise HTTPException(status_code=500, detail="Failed to queue job")

        return job

    except Exception as e:
        # Clean up file if something goes wrong
        try:
            if 'input_file_path' in locals():
                Path(input_file_path).unlink(missing_ok=True)
        except:
            pass
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{job_id}", response_model=ProcessingJobResponse)
async def get_job_status(
    job_id: UUID,
    db: Session = Depends(get_db),
):
    """Get job status and progress."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Check ownership (optional - free tier can view any job for now)
    # if job.user_id and job.user_id != user_id:
    #     raise HTTPException(status_code=403, detail="Not your job")

    return job


@router.get("", response_model=list[ProcessingJobResponse])
async def list_jobs(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
):
    """List user's jobs (most recent first). Requires authentication."""

    jobs = db.query(ProcessingJob).filter(
        ProcessingJob.user_id == user_id,
    ).order_by(ProcessingJob.created_at.desc()).limit(limit).all()

    return jobs


@router.post("/{job_id}/cancel", status_code=204)
async def cancel_job(
    job_id: UUID,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel a pending or processing job."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id and job.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not your job")

    if job.status not in ["pending", "queued", "processing"]:
        raise HTTPException(status_code=400, detail="Cannot cancel completed or failed jobs")

    job.status = "cancelled"
    db.commit()


@router.delete("/{job_id}", status_code=204)
async def delete_job(
    job_id: UUID,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a job and its files."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id and job.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not your job")

    # Delete files
    try:
        if job.input_file_path:
            Path(job.input_file_path).unlink(missing_ok=True)
        if job.output_file_path:
            Path(job.output_file_path).unlink(missing_ok=True)
    except Exception as e:
        logger.error(f"Failed to delete files for job {job_id}: {e}")

    # Delete from database
    db.delete(job)
    db.commit()


@router.delete("", status_code=200)
async def delete_all_jobs(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete all jobs for the current user and their files."""
    jobs = db.query(ProcessingJob).filter(ProcessingJob.user_id == user_id).all()

    deleted_count = 0
    for job in jobs:
        try:
            # Delete files
            if job.input_file_path:
                Path(job.input_file_path).unlink(missing_ok=True)
            if job.output_file_path:
                Path(job.output_file_path).unlink(missing_ok=True)

            # Delete from database
            db.delete(job)
            deleted_count += 1
        except Exception as e:
            logger.error(f"Failed to delete job {job.id}: {e}")
            continue

    db.commit()
    return {"deleted_count": deleted_count, "message": f"Deleted {deleted_count} job(s)"}


@router.get("/{job_id}/download")
async def download_result(
    job_id: UUID,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download the upscaled result."""
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id and job.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not your job")

    if job.status != "completed":
        raise HTTPException(status_code=400, detail=f"Job status is {job.status}, not completed")

    if not job.output_file_path:
        raise HTTPException(status_code=404, detail="Output file not found")

    output_path = Path(job.output_file_path)
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="Output file has been deleted")

    # Stream file from disk with correct filename (URL-encoded for special chars)
    encoded_filename = quote(output_path.name.encode('utf-8'), safe='')
    return FileResponse(
        path=output_path,
        media_type="application/octet-stream",
        filename=output_path.name,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
    )
