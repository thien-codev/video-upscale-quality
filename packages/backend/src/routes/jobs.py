"""Processing job routes."""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status
from uuid import UUID
from datetime import datetime, timedelta
from pathlib import Path
import logging

from db import get_db
from security import get_current_user
from models import ProcessingJob
from schemas import ProcessingJobResponse, EnhancementConfig
from config import get_settings
from sqlalchemy.orm import Session
from workers import process_image_upscale, process_video_upscale

router = APIRouter(prefix="/jobs")
settings = get_settings()
logger = logging.getLogger(__name__)


@router.post("", response_model=ProcessingJobResponse)
async def create_job(
    file: UploadFile = File(...),
    scale: int = 4,
    denoise_enabled: bool = False,
    face_enhance_enabled: bool = False,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create and queue a processing job.

    - **file**: Image or video file to upscale
    - **scale**: Upscale factor (2, 4, or 8)
    - **denoise_enabled**: Enable denoising
    - **face_enhance_enabled**: Enable face enhancement

    Returns job ID and status. Processing happens asynchronously.
    """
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

    # Validate scale
    if scale not in [2, 4, 8]:
        raise HTTPException(status_code=400, detail="Scale must be 2, 4, or 8")

    try:
        # Create job directory
        job_id = UUID(0)  # Will be replaced by DB
        job_dir = Path(settings.temp_dir)
        job_dir.mkdir(parents=True, exist_ok=True)

        # Save uploaded file
        input_file_path = job_dir / f"job_temp_{file.filename}"
        with open(input_file_path, "wb") as f:
            f.write(await file.read())

        # Calculate retention time
        retention_until = datetime.utcnow() + timedelta(hours=settings.file_retention_hours)

        # Create job record
        job = ProcessingJob(
            user_id=user_id,
            job_type=job_type,
            status="pending",
            input_filename=file.filename,
            input_file_type=file_type,
            input_file_path=str(input_file_path),
            config={
                "scale": scale,
                "denoise_strength": 0.5 if denoise_enabled else 0.0,
            },
            selected_enhancements={
                "denoise": denoise_enabled,
                "face_enhance": face_enhance_enabled,
            },
            credits_reserved=0.0,  # TODO: Calculate based on config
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
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get job status and progress."""
    job = db.query(ProcessingJob).filter(
        ProcessingJob.id == job_id,
        ProcessingJob.user_id == user_id,
    ).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return job


@router.get("", response_model=list[ProcessingJobResponse])
async def list_jobs(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
):
    """List user's jobs (most recent first)."""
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
    job = db.query(ProcessingJob).filter(
        ProcessingJob.id == job_id,
        ProcessingJob.user_id == user_id,
    ).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status not in ["pending", "queued", "processing"]:
        raise HTTPException(status_code=400, detail="Cannot cancel completed or failed jobs")

    # TODO: Cancel Celery task
    # TODO: Refund credits

    job.status = "cancelled"
    db.commit()


@router.get("/{job_id}/download")
async def download_result(
    job_id: UUID,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download the upscaled result. (TODO: Implement file streaming)"""
    job = db.query(ProcessingJob).filter(
        ProcessingJob.id == job_id,
        ProcessingJob.user_id == user_id,
    ).first()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status != "completed":
        raise HTTPException(status_code=400, detail=f"Job status is {job.status}, not completed")

    if not job.output_file_path:
        raise HTTPException(status_code=404, detail="Output file not found")

    output_path = Path(job.output_file_path)
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="Output file has been deleted")

    # TODO: Stream file from disk
    # For now, return path information
    return {
        "file_path": str(output_path),
        "message": "File streaming not yet implemented"
    }
