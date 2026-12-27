"""Celery background worker tasks for processing jobs."""

import logging
import sys
from pathlib import Path
from datetime import datetime
from uuid import UUID

from .celery_app import celery_app
from .db import SessionLocal
from .models import ProcessingJob, JobEvent, CreditTransaction, CreditWallet
from .config import get_settings
from .processors.local import LocalImageUpscaler, LocalVideoUpscaler
from .processors.base import ImageUpscaleConfig, VideoUpscaleConfig
from .ledger import refund_job
from .processors.runner import run_command
from .storage import get_storage, output_key
from .utils import output_filename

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
        if event_type in ("completed", "failed"):
            from .push import notify_job_finished
            notify_job_finished(db, job_id)  # once per job; never raises
    except Exception as e:
        logger.error(f"Failed to publish job event: {e}")
        db.rollback()
    finally:
        db.close()


def _target_size(job: ProcessingJob):
    """The exact (width, height) computed when the job was created; None for older jobs."""
    cfg = job.config or {}
    if cfg.get("output_width") and cfg.get("output_height"):
        return int(cfg["output_width"]), int(cfg["output_height"])
    return None


def _output_format(job: ProcessingJob) -> str:
    from .routes.jobs import _output_format_for
    file_type = 'video' if job.job_type == 'video_upscale' else 'image'
    return _output_format_for(file_type, job.config.get('output_format'), job.input_filename)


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


def _refund_credits(db, job: ProcessingJob, reason: str) -> bool:
    """Return the job's reserved credits once. Safe to call more than once."""
    return refund_job(db, job, reason)


class JobCancelled(Exception):
    pass


def _upscale_image(job: ProcessingJob, input_path: Path, out_dir: Path, progress_callback, should_cancel) -> dict:
    upscaler = LocalImageUpscaler(settings.upscale_script_dir)
    if not upscaler.get_capabilities().is_available:
        raise Exception("Image upscaler is not available")

    scale = int(job.config.get('scale', 4))
    output_path = out_dir / output_filename(job.input_filename, _output_format(job))
    config = ImageUpscaleConfig(
        scale_factor=scale,
        denoise_strength=job.config.get('denoise_strength', 0.0),
        sharpening=job.config.get('sharpening', 0.0),
        output_format=job.config.get('output_format', None),
        target_size=_target_size(job),
    )
    logger.info(f"Image upscale: input={input_path}, output={output_path}, scale={scale}")
    result = upscaler.upscale(input_path=input_path, output_path=output_path, config=config,
                              progress_callback=progress_callback, should_cancel=should_cancel)
    if result.get('cancelled'):
        raise JobCancelled()
    if not result['success']:
        raise Exception(result['error'])
    return {'output': result['output_path'], 'processing_time_seconds': result['processing_time_seconds'],
            'mode': result.get('mode'), 'notes': result.get('notes') or []}


def _upscale_video(job: ProcessingJob, input_path: Path, out_dir: Path, progress_callback, should_cancel) -> dict:
    upscaler = LocalVideoUpscaler(settings.upscale_script_dir)
    if not upscaler.get_capabilities().is_available:
        raise Exception("Video upscaler is not available")

    scale = int(job.config.get('scale', 4))
    out = out_dir / output_filename(job.input_filename, _output_format(job))
    config = VideoUpscaleConfig(scale_factor=scale, denoise_strength=job.config.get('denoise_strength', 0.0),
                                target_size=_target_size(job))

    if scale == 3 and not upscaler.use_cpu and not config.target_size:
        # GPU 2K path: AI 1080p then Lanczos to 2560x1440
        script_path = Path(settings.upscale_script_dir) / "video" / "upscale_video_2k.py"
        cmd = [sys.executable, str(script_path), str(input_path), "-o", str(out),
               "--denoise-strength", str(config.denoise_strength)]
        run = run_command(cmd, on_progress=progress_callback, should_cancel=should_cancel, timeout=14400)
        if run.cancelled:
            raise JobCancelled()
        if run.returncode != 0:
            raise Exception(run.stderr or run.stdout or "Unknown error")
        if not out.exists():
            raise Exception("2K output file was not created")
        return {'output': str(out), 'processing_time_seconds': run.duration_seconds}

    result = upscaler.upscale(
        input_path=input_path,
        output_1080p=out if scale == 2 else None,
        output_4k=out if scale == 4 else None,
        output_2k=out if scale == 3 else None,
        config=config,
        progress_callback=progress_callback,
        should_cancel=should_cancel,
    )
    if result.get('cancelled'):
        raise JobCancelled()
    if not result['success']:
        raise Exception(result['error'])
    output = result.get('output_2k') or result.get('output_4k') or result.get('output_1080p')
    return {'output': output, 'processing_time_seconds': result['processing_time_seconds']}


def run_job(job_id: str, worker_id: str = None, redelivered: bool = False) -> dict:
    """Process one job: fetch the input from storage, run the upscaler, store the
    result, and settle credits. `redelivered` is set when the broker hands the task out again after
    a worker died (acks_late): then a job still marked processing is taken over instead of skipped."""
    db = SessionLocal()
    job_id_uuid = UUID(job_id)
    job = None
    storage = get_storage()

    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id_uuid).first()
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {'status': 'failed', 'error': 'Job not found'}

        # Claim the job: only a pending/queued job starts (a cancelled one is skipped). A redelivered
        # task may also take over a job whose worker died while it was processing.
        startable = ("pending", "queued", "processing") if redelivered else ("pending", "queued")
        claimed = db.query(ProcessingJob).filter(
            ProcessingJob.id == job_id_uuid, ProcessingJob.status.in_(startable)
        ).update({ProcessingJob.status: "processing", ProcessingJob.started_at: datetime.utcnow(),
                  ProcessingJob.worker_id: worker_id, ProcessingJob.progress_percentage: 0},
                 synchronize_session=False)
        db.commit()
        db.refresh(job)
        if not claimed:
            logger.info(f"Job {job_id} is {job.status}; not processing it")
            return {'status': 'skipped', 'job_status': job.status}

        logger.info(f"Starting {job.job_type} job: {job_id}")
        publish_job_event(job_id_uuid, 'started', progress=0)

        def is_cancelled() -> bool:
            status = db.query(ProcessingJob.status).filter(ProcessingJob.id == job_id_uuid).scalar()
            db.commit()  # end the read transaction so the next check sees new commits
            return status == "cancelled"

        def progress_callback(progress: int, eta_seconds=None):
            db.query(ProcessingJob).filter(
                ProcessingJob.id == job_id_uuid, ProcessingJob.status == "processing"
            ).update({
                ProcessingJob.progress_percentage: int(progress),
                ProcessingJob.estimated_remaining_seconds: None if eta_seconds is None else int(round(eta_seconds)),
            }, synchronize_session=False)
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=int(progress),
                              message=None if eta_seconds is None else f"eta={int(round(eta_seconds))}s")

        with storage.local_copy(job.input_file_path) as input_path, storage.output_dir(job.id) as out_dir:
            if job.job_type == "video_upscale":
                result = _upscale_video(job, input_path, out_dir, progress_callback, is_cancelled)
            else:
                result = _upscale_image(job, input_path, out_dir, progress_callback, is_cancelled)

            local_output = Path(result['output'])
            key = output_key(job.id, local_output.name)
            storage.put_file(local_output, key)

        # Complete only if nobody cancelled the job in the meantime
        done = db.query(ProcessingJob).filter(
            ProcessingJob.id == job_id_uuid, ProcessingJob.status == "processing"
        ).update({
            ProcessingJob.output_file_path: key,
            ProcessingJob.status: "completed",
            ProcessingJob.completed_at: datetime.utcnow(),
            ProcessingJob.processing_time_seconds: result['processing_time_seconds'],
            **({ProcessingJob.processing_provider: f"local_cpu_{result['mode']}"} if result.get('mode') else {}),
            ProcessingJob.progress_percentage: 100,
            ProcessingJob.estimated_remaining_seconds: 0,
        }, synchronize_session=False)
        db.commit()
        db.refresh(job)
        if not done:
            storage.delete(key)
            raise JobCancelled()
        _consume_credits(db, job)
        db.commit()
        publish_job_event(job_id_uuid, 'completed', progress=100)
        logger.info(f"{job.job_type} completed: {job_id} -> {storage.name}:{key} mode={result.get('mode') or 'n/a'} notes={result.get('notes') or []}")
        return {'status': 'success', 'output_key': key}

    except JobCancelled:
        # The cancel endpoint already set the status and refunded the credits
        logger.info(f"Job {job_id} was cancelled; processing stopped")
        db.rollback()
        refund_job(db, job, "job cancelled")  # no-op when already refunded
        db.commit()
        publish_job_event(job_id_uuid, 'cancelled')
        return {'status': 'cancelled'}

    except Exception as e:
        logger.exception(f"Job {job_id} failed: {e}")
        if job is None:
            return {'status': 'failed', 'error': _user_error_message(e)}
        try:
            db.rollback()
            db.refresh(job)
            if job.status == "cancelled":
                refund_job(db, job, "job cancelled")
                db.commit()
                return {'status': 'cancelled'}
            job.status = "failed"
            job.error_message = _user_error_message(e)
            job.completed_at = datetime.utcnow()
            job.estimated_remaining_seconds = None
            _refund_credits(db, job, "job failed")
            db.commit()
            publish_job_event(job_id_uuid, 'failed', message=job.error_message)
        except Exception as db_error:
            logger.error(f"Failed to update job status: {db_error}")
            db.rollback()
        return {'status': 'failed', 'error': _user_error_message(e)}

    finally:
        db.close()


def _user_error_message(exc: Exception) -> str:
    """What the job's owner sees when processing fails. The full error (and any traceback
    from the upscaler script) stays in the worker log; it must not reach the UI."""
    text = str(exc)
    if "ffprobe" in text:
        return "The file could not be read as a video. It may be corrupted or not a real video file."
    return "Processing failed. Please try again with a different file or contact support."


@celery_app.task(bind=True)
def process_image_upscale(self, job_id: str):
    """Background task to upscale an image."""
    return run_job(job_id, worker_id=self.request.hostname, redelivered=bool(self.request.delivery_info and self.request.delivery_info.get("redelivered")))


@celery_app.task(bind=True)
def process_video_upscale(self, job_id: str):
    """Background task to upscale a video."""
    return run_job(job_id, worker_id=self.request.hostname, redelivered=bool(self.request.delivery_info and self.request.delivery_info.get("redelivered")))
