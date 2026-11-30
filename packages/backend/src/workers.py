"""Celery background worker tasks for processing jobs."""

import logging
from pathlib import Path
from datetime import datetime
from uuid import UUID

from .celery_app import celery_app
from .db import SessionLocal
from .models import ProcessingJob, JobEvent
from .config import get_settings
from .processors.local import LocalImageUpscaler, LocalVideoUpscaler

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


@celery_app.task(bind=True)
def process_image_upscale(self, job_id: str):
    """
    Background task to upscale an image.

    Args:
        job_id: UUID of the ProcessingJob
    """
    db = SessionLocal()
    job_id_uuid = UUID(job_id)

    try:
        # Get job
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id_uuid).first()
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {'status': 'failed', 'error': 'Job not found'}

        logger.info(f"Starting image upscaling job: {job_id}")

        # Update status
        job.status = "processing"
        job.started_at = datetime.utcnow()
        job.worker_id = self.request.hostname
        db.commit()

        # Publish event
        publish_job_event(job_id_uuid, 'started', progress=0)

        # Initialize upscaler
        upscaler = LocalImageUpscaler(settings.upscale_script_dir)

        # Check capabilities
        capabilities = upscaler.get_capabilities()
        if not capabilities.is_available:
            raise Exception("Image upscaler is not available")

        # Create output path
        input_path = Path(job.input_file_path)
        output_dir = input_path.parent
        output_filename = f"{input_path.stem}_upscaled_{job.config['scale']}x{input_path.suffix}"
        output_path = output_dir / output_filename

        # Upscale with progress callback
        def progress_callback(progress: int):
            job.progress_percentage = progress
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=progress)

        result = upscaler.upscale(
            input_path=input_path,
            output_path=output_path,
            config=job.config,  # This will need to be converted to ImageUpscaleConfig
            progress_callback=progress_callback,
        )

        # Handle result
        if not result['success']:
            raise Exception(result['error'])

        # Update job with result
        job.output_file_path = result['output_path']
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.processing_time_seconds = result['processing_time_seconds']
        job.progress_percentage = 100

        # Finalize credits (assume already reserved, now consume)
        job.credits_consumed = job.credits_reserved

        db.commit()

        # Publish completion event
        publish_job_event(job_id_uuid, 'completed', progress=100)

        logger.info(f"Image upscaling completed: {job_id}")

        return {
            'status': 'success',
            'output_path': result['output_path'],
        }

    except Exception as e:
        logger.exception(f"Image upscaling failed: {e}")

        try:
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()

            # Refund credits on failure
            job.credits_consumed = 0.0

            db.commit()

            # Publish failure event
            publish_job_event(job_id_uuid, 'failed', message=str(e))

        except Exception as db_error:
            logger.error(f"Failed to update job status: {db_error}")
            db.rollback()

        return {'status': 'failed', 'error': str(e)}

    finally:
        db.close()


@celery_app.task(bind=True)
def process_video_upscale(self, job_id: str):
    """
    Background task to upscale a video.

    Args:
        job_id: UUID of the ProcessingJob
    """
    db = SessionLocal()
    job_id_uuid = UUID(job_id)

    try:
        # Get job
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id_uuid).first()
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {'status': 'failed', 'error': 'Job not found'}

        logger.info(f"Starting video upscaling job: {job_id}")

        # Update status
        job.status = "processing"
        job.started_at = datetime.utcnow()
        job.worker_id = self.request.hostname
        db.commit()

        # Publish event
        publish_job_event(job_id_uuid, 'started', progress=0)

        # Initialize upscaler
        upscaler = LocalVideoUpscaler(settings.upscale_script_dir)

        # Check capabilities
        capabilities = upscaler.get_capabilities()
        if not capabilities.is_available:
            raise Exception("Video upscaler is not available")

        # Create output paths
        input_path = Path(job.input_file_path)
        output_dir = input_path.parent
        base_name = f"{input_path.stem}_upscaled_{job.config['scale']}x"

        output_1080p = output_dir / f"{base_name}_1080p{input_path.suffix}"
        output_4k = output_dir / f"{base_name}_4k{input_path.suffix}"

        # Upscale with progress callback
        def progress_callback(progress: int):
            job.progress_percentage = progress
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=progress)

        result = upscaler.upscale(
            input_path=input_path,
            output_1080p=output_1080p,
            output_4k=output_4k,
            config=job.config,
            progress_callback=progress_callback,
        )

        # Handle result
        if not result['success']:
            raise Exception(result['error'])

        # Update job with result (store 4K output if available, else 1080p)
        output_to_store = result['output_4k'] or result['output_1080p']

        job.output_file_path = output_to_store
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.processing_time_seconds = result['processing_time_seconds']
        job.progress_percentage = 100

        # Finalize credits
        job.credits_consumed = job.credits_reserved

        db.commit()

        # Publish completion event
        publish_job_event(job_id_uuid, 'completed', progress=100)

        logger.info(f"Video upscaling completed: {job_id}")

        return {
            'status': 'success',
            'output_1080p': result['output_1080p'],
            'output_4k': result['output_4k'],
        }

    except Exception as e:
        logger.exception(f"Video upscaling failed: {e}")

        try:
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()

            # Refund credits on failure
            job.credits_consumed = 0.0

            db.commit()

            # Publish failure event
            publish_job_event(job_id_uuid, 'failed', message=str(e))

        except Exception as db_error:
            logger.error(f"Failed to update job status: {db_error}")
            db.rollback()

        return {'status': 'failed', 'error': str(e)}

    finally:
        db.close()
