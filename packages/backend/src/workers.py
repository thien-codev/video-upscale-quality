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

        # Create output path with resolution suffix using original filename
        input_path = Path(job.input_file_path)
        output_dir = input_path.parent

        # Use original uploaded filename, not temp filename
        original_filename = Path(job.input_filename)

        # Map scale to resolution suffix
        scale = job.config.get('scale', 4)
        resolution_suffix = get_resolution_suffix(scale, file_type="image")

        # Get output format from config, use original extension as fallback
        output_format = job.config.get('output_format', original_filename.suffix.lstrip('.')).lower()
        # Ensure output format doesn't have a leading dot
        if output_format.startswith('.'):
            output_format = output_format[1:]

        output_filename = f"{original_filename.stem}{resolution_suffix}.{output_format}"
        output_path = output_dir / output_filename

        # Upscale with progress callback
        def progress_callback(progress: int):
            job.progress_percentage = progress
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=progress)

        # Convert dict config to ImageUpscaleConfig object
        scale_from_config = job.config.get('scale', 4)
        config = ImageUpscaleConfig(
            scale_factor=scale_from_config,
            denoise_strength=job.config.get('denoise_strength', 0.0),
            sharpening=job.config.get('sharpening', 0.0),
            output_format=job.config.get('output_format', None)
        )

        logger.info(f"🔍 DEBUG: job.config={job.config}")
        logger.info(f"Starting image upscale: input={input_path}, output={output_path}")
        logger.info(f"Config: scale={config.scale_factor} (from config: {scale_from_config}), denoise={config.denoise_strength}, sharpening={config.sharpening}")

        result = upscaler.upscale(
            input_path=input_path,
            output_path=output_path,
            config=config,
            progress_callback=progress_callback,
        )

        logger.info(f"Upscale result: {result}")

        # Handle result
        if not result['success']:
            logger.error(f"Upscale failed: {result['error']}")
            raise Exception(result['error'])

        logger.info(f"Upscale completed successfully: {output_path}")

        # Update job with result
        job.output_file_path = result['output_path']
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.processing_time_seconds = result['processing_time_seconds']
        job.progress_percentage = 100

        # Finalize credits (consume reserved credits)
        job.credits_consumed = job.credits_reserved

        # Create consumption transaction if user has credits
        if job.user_id and job.credits_reserved > 0:
            # Get wallet to record balance
            wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
            balance_before = wallet.total_credits if wallet else 0
            balance_after = balance_before - job.credits_reserved

            transaction = CreditTransaction(
                user_id=job.user_id,
                job_id=job.id,
                transaction_type="consume",
                credit_amount=-job.credits_reserved,
                balance_before=balance_before,
                balance_after=balance_after,
                description=f"Consumed {job.credits_reserved} credits for {job.job_type}",
            )
            db.add(transaction)
            logger.info(f"Consumed {job.credits_reserved} credits for user {job.user_id}. Balance: {balance_before} → {balance_after}")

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

            # Refund reserved credits to user
            if job.user_id and job.credits_reserved > 0:
                wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
                if wallet:
                    balance_before = wallet.total_credits
                    wallet.subscription_credits += job.credits_reserved

                    transaction = CreditTransaction(
                        user_id=job.user_id,
                        job_id=job.id,
                        transaction_type="refund",
                        credit_amount=job.credits_reserved,
                        balance_before=balance_before,
                        balance_after=wallet.total_credits,
                        description=f"Refunded {job.credits_reserved} credits due to job failure",
                    )
                    db.add(transaction)
                    logger.info(f"Refunded {job.credits_reserved} credits to user {job.user_id}")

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

        # Create output paths with resolution suffix using original filename
        input_path = Path(job.input_file_path)
        output_dir = input_path.parent

        # Use original uploaded filename, not temp filename
        original_filename = Path(job.input_filename)

        # Get output format from config, use original extension as fallback
        output_format = job.config.get('output_format', original_filename.suffix.lstrip('.')).lower()
        # Ensure output format doesn't have a leading dot
        if output_format.startswith('.'):
            output_format = output_format[1:]

        # Map scale to resolution suffix and determine which upscaler to use
        scale = job.config.get('scale', 4)
        # Ensure scale is int (may come as string from form)
        if isinstance(scale, str):
            scale = int(scale)

        logger.info(f"Video upscaling: scale={scale}, filename={original_filename}, format={output_format}")
        resolution_suffix = get_resolution_suffix(scale, file_type="video")
        logger.info(f"Generated suffix: {resolution_suffix}")
        base_name = f"{original_filename.stem}{resolution_suffix}"

        # Determine output paths based on scale
        if scale == 2:
            # HD (1080p) output only
            output_1080p = output_dir / f"{original_filename.stem}_1080p.{output_format}"
            output_4k = None
            output_2k = None
        elif scale == 3:
            # 2K output only
            output_2k = output_dir / f"{base_name}.{output_format}"
            output_1080p = None
            output_4k = None
        elif scale == 4:
            # 4K output only
            output_4k = output_dir / f"{original_filename.stem}_4k.{output_format}"
            output_1080p = None
            output_2k = None

        # Upscale with progress callback
        def progress_callback(progress: int):
            job.progress_percentage = progress
            db.commit()
            publish_job_event(job_id_uuid, 'progress', progress=progress)

        # Convert dict config to VideoUpscaleConfig object
        config = VideoUpscaleConfig(
            scale_factor=job.config.get('scale', 4),
            denoise_strength=job.config.get('denoise_strength', 0.0)
        )

        # For scale=3 (2K), use the 2K upscaler script
        if scale == 3 and not upscaler.use_cpu:
            script_path = Path(settings.upscale_script_dir) / "video" / "upscale_video_2k.py"
            cmd = [
                sys.executable,
                str(script_path),
                str(input_path),
                "-o", str(output_2k),
                "--denoise-strength", str(config.denoise_strength),
            ]

            logger.info(f"Starting 2K video upscaling: {' '.join(cmd[:3])}...")
            start_time = time.time()

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            stdout, stderr = process.communicate(timeout=14400)
            processing_time = time.time() - start_time

            if process.returncode != 0:
                error_msg = stderr or stdout or "Unknown error"
                logger.error(f"2K video upscaling failed: {error_msg}")
                result = {
                    'success': False,
                    'error': error_msg,
                    'output_1080p': None,
                    'output_4k': None,
                    'output_2k': None,
                    'processing_time_seconds': processing_time,
                }
            else:
                if not output_2k.exists():
                    result = {
                        'success': False,
                        'error': '2K output file was not created',
                        'output_1080p': None,
                        'output_4k': None,
                        'output_2k': None,
                        'processing_time_seconds': processing_time,
                    }
                else:
                    result = {
                        'success': True,
                        'output_1080p': None,
                        'output_4k': None,
                        'output_2k': str(output_2k),
                        'processing_time_seconds': processing_time,
                    }
        else:
            # Regular upscaler: scale=2 (1080p), scale=4 (4K), and scale=3 (2K) in CPU mode
            result = upscaler.upscale(
                input_path=input_path,
                output_1080p=output_1080p,
                output_4k=output_4k,
                config=config,
                progress_callback=progress_callback,
                output_2k=output_2k,
            )

        # Handle result
        if not result['success']:
            raise Exception(result['error'])

        # Update job with result (store 2K, 4K, or 1080p output)
        output_to_store = result.get('output_2k') or result.get('output_4k') or result.get('output_1080p')

        job.output_file_path = output_to_store
        job.status = "completed"
        job.completed_at = datetime.utcnow()
        job.processing_time_seconds = result['processing_time_seconds']
        job.progress_percentage = 100

        # Finalize credits (consume reserved credits)
        job.credits_consumed = job.credits_reserved

        # Create consumption transaction if user has credits
        if job.user_id and job.credits_reserved > 0:
            # Get wallet to record balance
            wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
            balance_before = wallet.total_credits if wallet else 0
            balance_after = balance_before - job.credits_reserved

            transaction = CreditTransaction(
                user_id=job.user_id,
                job_id=job.id,
                transaction_type="consume",
                credit_amount=-job.credits_reserved,
                balance_before=balance_before,
                balance_after=balance_after,
                description=f"Consumed {job.credits_reserved} credits for {job.job_type}",
            )
            db.add(transaction)
            logger.info(f"Consumed {job.credits_reserved} credits for user {job.user_id}. Balance: {balance_before} → {balance_after}")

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

            # Refund reserved credits to user
            if job.user_id and job.credits_reserved > 0:
                wallet = db.query(CreditWallet).filter(CreditWallet.user_id == job.user_id).first()
                if wallet:
                    balance_before = wallet.total_credits
                    wallet.subscription_credits += job.credits_reserved

                    transaction = CreditTransaction(
                        user_id=job.user_id,
                        job_id=job.id,
                        transaction_type="refund",
                        credit_amount=job.credits_reserved,
                        balance_before=balance_before,
                        balance_after=wallet.total_credits,
                        description=f"Refunded {job.credits_reserved} credits due to job failure",
                    )
                    db.add(transaction)
                    logger.info(f"Refunded {job.credits_reserved} credits to user {job.user_id}")

            db.commit()

            # Publish failure event
            publish_job_event(job_id_uuid, 'failed', message=str(e))

        except Exception as db_error:
            logger.error(f"Failed to update job status: {db_error}")
            db.rollback()

        return {'status': 'failed', 'error': str(e)}

    finally:
        db.close()
