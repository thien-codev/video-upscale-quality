"""Celery background tasks."""

import os
import shutil
from datetime import datetime
from pathlib import Path

from celery import shared_task
from sqlalchemy.orm import Session

from .celery_app import celery_app
from .config import get_settings
from .db import SessionLocal
from .models import ProcessingJob

settings = get_settings()


@celery_app.task(bind=True, name="tasks.cleanup_expired_jobs")
def cleanup_expired_jobs(self):
    """
    Delete files and database records for jobs past retention time.

    Runs hourly via Celery Beat.
    """
    db = SessionLocal()
    try:
        # Find expired jobs
        expired_jobs = db.query(ProcessingJob).filter(
            ProcessingJob.retention_until <= datetime.utcnow()
        ).all()

        cleanup_count = 0

        for job in expired_jobs:
            try:
                # Delete temporary files from disk
                if job.input_file_path:
                    input_path = Path(job.input_file_path)
                    if input_path.exists():
                        input_path.unlink()

                if job.output_file_path:
                    output_path = Path(job.output_file_path)
                    if output_path.exists():
                        output_path.unlink()

                # Clean up job directory if empty
                job_dir = Path(job.input_file_path).parent if job.input_file_path else None
                if job_dir and job_dir.exists():
                    try:
                        job_dir.rmdir()  # Only removes if empty
                    except OSError:
                        pass  # Directory not empty, leave it

                # Delete from database
                db.delete(job)
                cleanup_count += 1

            except Exception as e:
                print(f"Error cleaning up job {job.id}: {e}")
                continue

        db.commit()

        return {
            "status": "success",
            "cleaned_jobs": cleanup_count,
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        db.rollback()
        return {
            "status": "failed",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }
    finally:
        db.close()


# Schedule the cleanup task to run every hour
celery_app.conf.beat_schedule = {
    'cleanup-expired-jobs': {
        'task': 'tasks.cleanup_expired_jobs',
        'schedule': 3600.0,  # Every hour
    },
}
