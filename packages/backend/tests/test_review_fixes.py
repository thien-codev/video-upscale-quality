"""Review fixes: reaper timeout, broker inspection, rate limit fallback, docs in production."""

import logging
import uuid
from datetime import datetime, timedelta

from src.models import ProcessingJob

from .conftest import png_bytes


def test_reaper_timeout_exceeds_celery_hard_limit(monkeypatch):
    from src import tasks
    monkeypatch.setattr(tasks.settings, "reaper_processing_timeout_minutes", 5)
    monkeypatch.setattr(tasks.settings, "job_timeout_seconds", 7200)
    assert tasks.effective_processing_timeout_minutes() == 130


def test_reaper_caps_total_age_of_a_redelivered_job(app_client, auth_headers, queued, db_session):
    from src.tasks import reap_stuck_jobs
    jid = app_client.post("/api/v1/jobs", headers=auth_headers, data={"scale": "2"},
                          files={"file": ("a.png", png_bytes(), "image/png")}).json()["id"]
    now = datetime.utcnow()
    job = db_session.get(ProcessingJob, uuid.UUID(jid))
    job.status, job.started_at, job.created_at = "processing", now - timedelta(minutes=1), now - timedelta(days=2)
    db_session.commit()
    assert reap_stuck_jobs(db_session, now=now, known_task_ids=lambda: set())["processing"] == [jid]


def test_queued_task_ids_unknown_when_inspect_has_no_reply(monkeypatch):
    from src import tasks

    class Insp:
        active = reserved = scheduled = staticmethod(lambda: None)
    monkeypatch.setattr(tasks.celery_app.control, "inspect", lambda timeout=1.0: Insp())
    assert tasks.queued_task_ids() is None


def test_queued_task_ids_reads_unacked_hash(monkeypatch):
    import redis
    from src import tasks
    tid = "11111111-2222-3333-4444-555555555555"

    class Insp:
        active = reserved = scheduled = staticmethod(lambda: {})

    class R:
        def lrange(self, *a): return []
        def hvals(self, name):
            assert name == "unacked"
            return [('[{"headers": {"id": "%s"}}, "x", "celery"]' % tid).encode()]
    monkeypatch.setattr(tasks.celery_app.control, "inspect", lambda timeout=1.0: Insp())
    monkeypatch.setattr(redis.Redis, "from_url", staticmethod(lambda *a, **k: R()))
    assert tasks.queued_task_ids() == {tid}


def test_redis_rate_limit_failure_counts_in_memory_and_logs_once(monkeypatch, caplog):
    from src import ratelimit

    class Broken:
        def pipeline(self): raise ConnectionError("down")
    store = ratelimit._RedisStore.__new__(ratelimit._RedisStore)
    store._r, store._fallback, store._last_logged = Broken(), ratelimit._MemoryStore(), 0.0
    with caplog.at_level(logging.ERROR, logger="src.ratelimit"):
        counts = [store.hit("k", 60)[0] for _ in range(3)]
    assert counts == [1, 2, 3]  # limited per process, neither locked out nor unlimited
    assert len([r for r in caplog.records if "Redis unavailable" in r.message]) == 1


def test_docs_hidden_in_production_and_served_in_dev(app_client):
    from src.config import Settings
    assert app_client.get("/docs").status_code == 200
    assert app_client.get("/openapi.json").status_code == 200
    prod = Settings(environment="production", jwt_secret="x" * 64)
    assert prod.docs_are_enabled is False
    assert Settings(environment="production", jwt_secret="x" * 64, docs_enabled=True).docs_are_enabled is True
    assert Settings(environment="development").docs_are_enabled is True
