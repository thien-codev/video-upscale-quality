"""Celery background worker tasks for processing jobs."""

import logging
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime
from uuid import UUID

from .celery_app import celery_app
from .db import SessionLocal
from .models import ProcessingJob, JobEvent, CreditTransaction, CreditWallet
from .config import get_settings
from .processors.local import LocalImageUpscaler, LocalVideoUpscaler
from .processors.base import ImageUpscaleConfig, VideoUpscaleConfig
from .storage import get_storage, output_key
from .utils import get_resolution_suffix

logger = logging.getLogger(__name__)
settings = get_settings()


def publish_job_event(job_id: UUID, event_type: str, progress: int = None, message: str = None):
    """
    Publish a job event to the database for real-time updates.

    Args:
        job_id: Job ID
        event_type: 'started', 'progress', 'completed', 'failed'
        progress: Progress percentage (0-100)
        message: Optional message
    """
    db = SessionLocal()
    try:
        event = JobEvent(
            job_id=job_id,
            event_type=event_type,
            progress_percentage=progress,
            message=message,
        )
        db.add(event)
        db.commit()
        logger.debug(f"Published job event: {job_id} - {event_type} ({progress}%)")
    except Exception as e:
        logger.error(f"Failed to publish job event: {e}")
        db.rollback()
    finally:
        db.close()


def _output_format(job: ProcessingJob) -> str:
    original = Path(job.input_filename)
    fmt = (job.config.get('output_format') or original.suffix.lstrip('.')).lower()
    return fmt.lstrip('.')


def _consume_credits(db, job: ProcessingJob) -> None:
    """Credits were taken from the wallet when the job was reserved; record the consumption."""
    job.credits_consumed = job.credits_reserved
    if job.user_id and job.credits_reserved > 0:
        wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
        balance = wallet.total_credits if wallet else 0
        db.add(CreditTransaction(
            user_id=job.user_id,
            job_id=job.id,
            transaction_type="consume",
            # The wallet was already debited by the 'reserve' row, so this row
            # moves no credits; summing credit_amount still equals the balance.
            credit_amount=0.0,
            balance_before=balance,
            balance_after=balance,
            description=f"Consumed {job.credits_reserved} reserved credits for {job.job_type}",
        ))


def _refund_credits(db, job: ProcessingJob, reason: str) -> None:
    job.credits_consumed = 0.0
    if job.user_id and job.credits_reserved > 0:
        wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
        if wallet:
            balance_before = wallet.total_credits
            wallet.subscription_credits += job.credits_reserved
            db.add(CreditTransaction(
                user_id=job.user_id,
                job_id=job.id,
                transaction_type="refund",
                credit_amount=job.credits_reserved,
                balance_before=balance_before,
                balance_after=wallet.total_credits,
                description=f"Refunded {job.credits_reserved} credits: {reason}",
            ))
            logger.info(f"Refunded {job.credits_reserved} credits to user {job.user_id}")


def _upscale_image(job: ProcessingJob, input_path: Path, out_dir: Path, progress_callback) -> dict:
    upscaler = LocalImageUpscaler(settings.upscale_script_dir)
    if not upscaler.get_capabilities().is_available:
        raise Exception("Image upscaler is not available")

    scale = int(job.config.get('scale', 4))
    output_path = out_dir / f"{Path(job.input_filename).stem}{get_resolution_suffix(scale, 'image')}.{_output_format(job)}"
    config = ImageUpscaleConfig(
        scale_factor=scale,
        denoise_strength=job.config.get('denoise_strength', 0.0),
        sharpening=job.config.get('sharpening', 0.0),
        output_format=job.config.get('output_format', None),
    )
    logger.info(f"Image upscale: input={input_path}, output={output_path}, scale={scale}")
    result = upscaler.upscale(input_path=input_path, output_path=output_path, config=config,
                              progress_callback=progress_callback)
    if not result['success']:
        raise Exception(result['error'])
    return {'output': result['output_path'], 'processing_time_seconds': result['processing_time_seconds']}


def _upscale_video(job: ProcessingJob, input_path: Path, out_dir: Path, progress_callback) -> dict:
    upscaler = LocalVideoUpscaler(settings.upscale_script_dir)
    if not upscaler.get_capabilities().is_available:
        raise Exception("Video upscaler is not available")

    scale = int(job.config.get('scale', 4))
    stem = Path(job.input_filename).stem
    out = out_dir / f"{stem}{get_resolution_suffix(scale, 'video')}.{_output_format(job)}"
    config = VideoUpscaleConfig(scale_factor=scale, denoise_strength=job.config.get('denoise_strength', 0.0))

    if scale == 3 and not upscaler.use_cpu:
        # GPU 2K path: AI 1080p then Lanczos to 2560x1440
        script_path = Path(settings.upscale_script_dir) / "video" / "upscale_video_2k.py"
        cmd = [sys.executable, str(script_path), str(input_path), "-o", str(out),
               "--denoise-strength", str(config.denoise_strength)]
        start = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=14400)
        if proc.returncode != 0:
            raise Exception(proc.stderr or proc.stdout or "Unknown error")
        if not out.exists():
            raise Exception("2K output file was not created")
        return {'output': str(out), 'processing_time_seconds': time.time() - start}

    result = upscaler.upscale(
        input_path=input_path,
        output_1080p=out if scale == 2 else None,
        output_4k=out if scale == 4 else None,
        output_2k=out if scale == 3 else None,
        config=config,
        progress_callback=progress_callback,
    )
    if not result['success']:
        raise Exception(result['error'])
    output = result.get('output_2k') or result.get('output_4k') or result.get('output_1080p')
    return {'output': output, 'processing_time_seconds': result['processing_time_seconds']}


def run_job(job_id: str, worker_id: str = None) -> dict:
    """Process one job: fetch the input from storage, run the upscaler, store the
    result, and settle credits."""
    db = SessionLocal()
    job_id_uuid = UUID(job_id)
    job = None
    storage = get_storage()

    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id_uuid).first()
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {'status': 'failed', 'error': 'Job not found'}

        logger.info(f"Starting {job.job_type} job: {job_id}")
        job.status = "processing"
        job.started_at = datetime.utcnow()
        job.worker_id = worker_id
        db.commit()
        publish_job_event(job_id_uuid, 'started', progress=0)

        def progress_callback(progress: int):
            job.progress_percentage = progress
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=progress)

        with storage.local_copy(job.input_file_path) as input_path, storage.output_dir(job.id) as out_dir:
            if job.job_type == "video_upscale":
                result = _upscale_video(job, input_path, out_dir, progress_callback)
            else:
                result = _upscale_image(job, input_path, out_dir, progress_callback)

            local_output = Path(result['output'])
            key = output_key(job.id, local_output.name)
            storage.put_file(local_output, key)

        job.output_file_path = key
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.processing_time_seconds = result['processing_time_seconds']
        job.progress_percentage = 100
        _consume_credits(db, job)
        db.commit()
        publish_job_event(job_id_uuid, 'completed', progress=100)
        logger.info(f"{job.job_type} completed: {job_id} -> {storage.name}:{key}")
        return {'status': 'success', 'output_key': key}

    except Exception as e:
        logger.exception(f"Job {job_id} failed: {e}")
        if job is None:
            return {'status': 'failed', 'error': str(e)}
        try:
            db.rollback()
            job.status = "failed"
            job.error_message = str(e)[:4000]
            job.completed_at = datetime.utcnow()
            _refund_credits(db, job, "job failed")
            db.commit()
            publish_job_event(job_id_uuid, 'failed', message=str(e)[:4000])
        except Exception as db_error:
            logger.error(f"Failed to update job status: {db_error}")
            db.rollback()
        return {'status': 'failed', 'error': str(e)}

    finally:
        db.close()


@celery_app.task(bind=True)
def process_image_upscale(self, job_id: str):
    """Background task to upscale an image."""
    return run_job(job_id, worker_id=self.request.hostname)


@celery_app.task(bind=True)
def process_video_upscale(self, job_id: str):
    """Background task to upscale a video."""
    return run_job(job_id, worker_id=self.request.hostname)
