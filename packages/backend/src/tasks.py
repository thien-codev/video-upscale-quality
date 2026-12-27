"""Celery background tasks."""

import logging
import re
from typing import Optional
from datetime import datetime, timedelta

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .celery_app import celery_app
from .config import get_settings
from .db import SessionLocal
from .ledger import refund_job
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


REAPED_PROCESSING_MESSAGE = "Processing took too long and was stopped. Your credits were returned. Please try again."
REAPED_PENDING_MESSAGE = "The job was lost before it started. Your credits were returned. Please try again."


def queued_task_ids() -> Optional[set]:
    """Ids of tasks the broker or a worker still holds (waiting in the Redis queue, reserved,
    scheduled or running), or None when that cannot be found out (then nothing is assumed lost)."""
    ids: set = set()
    try:
        inspect = celery_app.control.inspect(timeout=1.0)
        for call in (inspect.active, inspect.reserved, inspect.scheduled):
            reply = call()
            if reply is None:  # no worker answered: we know nothing, so reap nothing
                logger.warning("reaper: no worker replied to inspect")
                return None
            for tasks in reply.values():
                for t in tasks:
                    ids.add(str((t.get("request") or t).get("id")))
    except Exception as e:
        logger.warning("reaper: could not inspect workers: %s", e)
        return None
    try:
        import redis

        r = redis.Redis.from_url(settings.celery_broker_url, socket_timeout=2)
        for raw in r.lrange("celery", 0, 20000):
            ids.update(i.decode() for i in re.findall(rb'"id": ?"([0-9a-f-]{36})"', raw))
        # acks_late: a task a worker has taken but not acked sits in the "unacked" hash, not in the queue
        for raw in r.hvals("unacked"):
            ids.update(i.decode() for i in re.findall(rb'"id": ?"([0-9a-f-]{36})"', raw))
    except Exception as e:
        logger.warning("reaper: could not read the broker queue: %s", e)
        return None
    return ids


def effective_processing_timeout_minutes() -> int:
    """The reaper must never act before Celery's hard limit has killed the task: at least
    job_timeout_seconds/60 + 10 minutes, whatever REAPER_PROCESSING_TIMEOUT_MINUTES says."""
    return max(settings.reaper_processing_timeout_minutes, settings.job_timeout_seconds // 60 + 10)


def _fail_and_refund(db: Session, job_id, from_statuses: tuple, message: str) -> bool:
    """Atomically move one job to failed (only if it is still in from_statuses) and refund it once."""
    changed = db.query(ProcessingJob).filter(
        ProcessingJob.id == job_id, ProcessingJob.status.in_(from_statuses)
    ).update({
        ProcessingJob.status: "failed",
        ProcessingJob.error_message: message,
        ProcessingJob.completed_at: datetime.utcnow(),
        ProcessingJob.estimated_remaining_seconds: None,
    }, synchronize_session=False)
    if not changed:
        db.rollback()
        return False
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).one()
    db.refresh(job)
    refund_job(db, job, "job stopped by the reaper")
    db.commit()
    return True


def reap_stuck_jobs(db: Session, now: datetime = None, known_task_ids=queued_task_ids) -> dict:
    """Fail and refund jobs the workers lost (R1).

    - processing for longer than reaper_processing_timeout_minutes: the worker died or hung.
    - pending/queued for longer than reaper_pending_timeout_minutes AND not found in the broker or on
      a worker: the queue message was lost. A job that is merely waiting in a long queue is left alone.
      If the broker cannot be inspected, a pending job is only reaped after the processing timeout.
    Safe to run often and from several beats: each job is moved with one conditional UPDATE."""
    now = now or datetime.utcnow()
    result = {"processing": [], "pending": []}

    timeout = effective_processing_timeout_minutes()
    # A redelivered job restarts started_at, so also cap the total age from created_at. Otherwise a job
    # that keeps being redelivered could live forever. 3x leaves room for queueing plus a full run.
    max_age = 3 * timeout
    stuck = db.query(ProcessingJob.id).filter(
        ProcessingJob.status == "processing",
        or_(
            and_(ProcessingJob.started_at.isnot(None),
                 ProcessingJob.started_at < now - timedelta(minutes=timeout)),
            ProcessingJob.created_at < now - timedelta(minutes=max_age),
        ),
    ).all()
    for (job_id,) in stuck:
        if _fail_and_refund(db, job_id, ("processing",), REAPED_PROCESSING_MESSAGE):
            result["processing"].append(str(job_id))

    waiting = db.query(ProcessingJob.id, ProcessingJob.created_at).filter(
        ProcessingJob.status.in_(("pending", "queued")),
        ProcessingJob.created_at < now - timedelta(minutes=settings.reaper_pending_timeout_minutes),
    ).all()
    if waiting:
        known = known_task_ids()
        hard_limit = now - timedelta(minutes=timeout)
        for job_id, created_at in waiting:
            lost = (str(job_id) not in known) if known is not None else created_at < hard_limit
            if lost and _fail_and_refund(db, job_id, ("pending", "queued"), REAPED_PENDING_MESSAGE):
                result["pending"].append(str(job_id))

    from uuid import UUID
    from .workers import publish_job_event
    for job_id in result["processing"] + result["pending"]:
        publish_job_event(UUID(job_id), "failed", message="stopped by the reaper")
    if result["processing"] or result["pending"]:
        logger.warning("reaper failed and refunded %d processing and %d pending job(s)",
                       len(result["processing"]), len(result["pending"]))
    return result


@celery_app.task(bind=True, name="tasks.reap_stuck_jobs")
def reap_stuck_jobs_task(self):
    """Runs every few minutes via Celery Beat."""
    db = SessionLocal()
    try:
        return {"status": "success", **reap_stuck_jobs(db)}
    except Exception as e:
        db.rollback()
        logger.exception("Reaper failed")
        return {"status": "failed", "error": str(e)}
    finally:
        db.close()


# Beat schedule: retention cleanup hourly, the reaper every few minutes
celery_app.conf.beat_schedule = {
    'cleanup-expired-jobs': {
        'task': 'tasks.cleanup_expired_jobs',
        'schedule': 3600.0,  # Every hour
    },
    'reap-stuck-jobs': {
        'task': 'tasks.reap_stuck_jobs',
        'schedule': float(settings.reaper_interval_seconds),
    },
}
