"""Celery background tasks."""

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from .celery_app import celery_app
from .config import get_settings
from .db import SessionLocal
from .models import ProcessingJob
from .storage import get_storage, job_prefix

logger = logging.getLogger(__name__)

settings = get_settings()


def cleanup_expired_files(db: Session, now: datetime = None) -> int:
    """Delete stored files of jobs past retention_until. The job rows stay (history
    and the credit ledger point at them); files_deleted_at records the cleanup."""
    now = now or datetime.utcnow()
    storage = get_storage()
    expired = db.query(ProcessingJob).filter(
        ProcessingJob.retention_until <= now,
        ProcessingJob.files_deleted_at.is_(None),
    ).all()

    cleaned = 0
    for job in expired:
        try:
            for key in (job.input_file_path, job.output_file_path):
                if key:
                    storage.delete(key)
            storage.delete_prefix(job_prefix(job.id))
            job.files_deleted_at = now
            cleaned += 1
        except Exception:
            logger.exception("Error cleaning up files of job %s", job.id)
    db.commit()

    from .routes.uploads import cleanup_expired_uploads
    removed = cleanup_expired_uploads(db, now)
    if removed:
        logger.info("Removed %d expired upload session(s)", removed)
    return cleaned


@celery_app.task(bind=True, name="tasks.cleanup_expired_jobs")
def cleanup_expired_jobs(self):
    """Delete files of jobs past retention time. Runs hourly via Celery Beat."""
    db = SessionLocal()
    try:
        cleaned = cleanup_expired_files(db)
        logger.info("Retention cleanup removed files of %d job(s)", cleaned)
        return {"status": "success", "cleaned_jobs": cleaned, "timestamp": datetime.utcnow().isoformat()}
    except Exception as e:
        db.rollback()
        logger.exception("Retention cleanup failed")
        return {"status": "failed", "error": str(e), "timestamp": datetime.utcnow().isoformat()}
    finally:
        db.close()


# Schedule the cleanup task to run every hour
celery_app.conf.beat_schedule = {
    'cleanup-expired-jobs': {
        'task': 'tasks.cleanup_expired_jobs',
        'schedule': 3600.0,  # Every hour
    },
}
