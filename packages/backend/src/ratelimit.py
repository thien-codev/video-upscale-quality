"""Rate limits and the guest quota (issue #24).

Fixed windows keyed by scope + identity. Backend "memory" (one API process) or
"redis" (shared by several API workers / hosts). A limit hit returns 429
rate_limited with a Retry-After header.

Guest quota: anonymous jobs per IP per UTC day. The key includes the date, so
the quota resets at midnight UTC.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from fastapi import Depends, Request

from .config import get_settings
from .errors import ApiError

logger = logging.getLogger(__name__)


class _MemoryStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._counts: dict[str, tuple[int, float]] = {}

    def hit(self, key: str, window: int) -> tuple[int, int]:
        """Count one hit. Returns (count, seconds until the window resets)."""
        now = time.time()
        with self._lock:
            count, reset_at = self._counts.get(key, (0, 0.0))
            if now >= reset_at:
                count, reset_at = 0, now + window
            count += 1
            self._counts[key] = (count, reset_at)
            if len(self._counts) > 100_000:  # bound memory: drop expired windows
                for k in [k for k, (_, r) in self._counts.items() if r <= now]:
                    del self._counts[k]
            return count, max(1, int(reset_at - now))

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


class _RedisStore:
    """Fixed-window counters in Redis, shared by every API process. If Redis fails, the hit is
    counted in this process's memory instead (a per-process limit, never "no limit")."""

    def __init__(self, url: str):
        import redis

        self._r = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        self._fallback = _MemoryStore()
        self._last_logged = 0.0

    def hit(self, key: str, window: int) -> tuple[int, int]:
        try:
            pipe = self._r.pipeline()
            pipe.incr(f"rl:{key}")
            pipe.ttl(f"rl:{key}")
            count, ttl = pipe.execute()
            if ttl is None or ttl < 0:
                self._r.expire(f"rl:{key}", window)
                ttl = window
            return int(count), int(ttl)
        except Exception as e:
            now = time.monotonic()
            if now - self._last_logged >= 60 or self._last_logged == 0.0:  # once a minute, not per request
                self._last_logged = now
                logger.error("rate limit Redis unavailable, counting in memory: %s", e)
            return self._fallback.hit(key, window)

    def reset(self) -> None:
        self._fallback.reset()


_store = None


def _redis_configured(settings) -> bool:
    """auto mode: Redis is used when REDIS_URL was given (environment or .env), not for the built-in default."""
    return "redis_url" in settings.model_fields_set


def get_store():
    global _store
    if _store is None:
        settings = get_settings()
        backend = (settings.rate_limit_backend or "auto").lower()
        use_redis = backend == "redis" or (backend == "auto" and _redis_configured(settings))
        _store = _RedisStore(settings.redis_url) if use_redis else _MemoryStore()
    return _store


def reset_for_tests() -> None:
    global _store
    _store = None


def trusted_proxy_networks() -> list:
    """TRUSTED_PROXIES parsed to ip networks. Bad entries are logged and skipped."""
    import ipaddress

    nets = []
    for raw in (get_settings().trusted_proxies or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            nets.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            logger.error("ignoring invalid TRUSTED_PROXIES entry: %r", raw)
    return nets


def _in(nets, ip: str) -> bool:
    import ipaddress

    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in n for n in nets)


def client_ip(request: Request) -> str:
    """The caller's address. X-Forwarded-For is believed only when the direct peer is a trusted
    proxy (TRUSTED_PROXIES); the chain is read from the right, skipping trusted proxies, so a
    client cannot choose its own address by sending the header itself."""
    settings = get_settings()
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if not forwarded:
        return peer
    nets = trusted_proxy_networks()
    if nets:
        if not _in(nets, peer):
            return peer
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        for hop in reversed(hops):
            if not _in(nets, hop):
                return hop
        return hops[0] if hops else peer
    if settings.trust_proxy_headers:  # legacy: any peer is believed
        logger.warning("TRUST_PROXY_HEADERS without TRUSTED_PROXIES: X-Forwarded-For is trusted from any peer")
        return forwarded.split(",")[0].strip()
    return peer


def enforce(scope: str, identity: str, limit: int, window: int, message: str) -> None:
    """Count a hit and raise 429 once the limit is passed. No-op when limits are disabled."""
    settings = get_settings()
    if not settings.rate_limit_enabled or limit <= 0:
        return
    try:
        count, retry_after = get_store().hit(f"{scope}:{identity}", window)
    except Exception as e:  # a broken Redis must not take the API down
        logger.error("rate limit store unavailable: %s", e)
        return
    if count > limit:
        raise ApiError(429, "rate_limited", message, headers={"Retry-After": str(retry_after)},
                       limit=limit, retry_after=retry_after, scope=scope)


def limit_by_ip(scope: str, per_minute_setting: str) -> Callable:
    """FastAPI dependency: per-IP limit of the setting per minute."""

    def dependency(request: Request) -> None:
        limit = getattr(get_settings(), per_minute_setting)
        enforce(scope, client_ip(request), limit, 60, "Too many requests. Please wait a moment and try again.")

    return dependency


def guest_quota_identity(request: Request) -> str:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{client_ip(request)}:{day}"


def seconds_to_midnight_utc() -> int:
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return max(1, int((midnight - now).total_seconds()))


def enforce_job_creation(request: Request, user_id, file_count: int) -> None:
    """Job creation limits (B11): signed-in users per minute; guests per IP per minute
    and the daily guest quota, counted per file."""
    settings = get_settings()
    if user_id is not None:
        enforce("jobs-user", str(user_id), settings.rate_limit_jobs_per_minute_user, 60,
                "Too many uploads. Please wait a moment and try again.")
        return
    ip = client_ip(request)
    enforce("guest-jobs", ip, settings.rate_limit_jobs_per_minute_ip, 60,
            "Too many uploads. Please wait a moment and try again.")
    for _ in range(file_count):
        enforce("guest-daily", guest_quota_identity(request), settings.guest_jobs_per_day,
                seconds_to_midnight_utc(),
                "Free guest jobs for today are used up. Sign in for more, or try again tomorrow.")
