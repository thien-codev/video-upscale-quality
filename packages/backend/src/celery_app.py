"""Celery configuration and task definitions."""

from celery import Celery
from celery.signals import setup_logging

from .config import get_settings

settings = get_settings()

# Create Celery app
celery_app = Celery(
    "upscale",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend_url,
)

# Configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.job_timeout_seconds,
    task_soft_time_limit=settings.job_timeout_seconds - 60,  # Give 60s to cleanup
    worker_prefetch_multiplier=1,  # Process one task at a time
    worker_max_tasks_per_child=1000,
    result_expires=3600,  # Expire results after 1 hour
    # Acknowledge after the task ends, and put it back if the worker process dies mid-job
    # (OOM kill, deploy). run_job lets a redelivered job start again; the reaper fails the rest.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Redis redelivers unacknowledged tasks after this; keep it above the hard time limit so a
    # job that is still running is never started a second time.
    broker_transport_options={"visibility_timeout": max(7200, settings.job_timeout_seconds * 2)},
)



@setup_logging.connect
def _configure_worker_logging(**kwargs):
    """Use the app's logging (JSON when LOG_FORMAT=json) in workers and beat."""
    from .logging_config import configure_logging

    configure_logging(settings)


# Import tasks so they're registered
from . import workers, tasks  # noqa: F401, E402


@celery_app.task(bind=True)
def debug_task(self):
    """Debug task for testing Celery."""
    print(f"Request: {self.request!r}")
