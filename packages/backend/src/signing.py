"""Short-lived signed URLs for job results (issue #21).

Native video players, image loaders and share sheets cannot send an Authorization
header, so the API hands out URLs that carry their own proof: an expiry time and an
HMAC-SHA256 signature over (job id, what the URL serves, expiry). A signature for
one job or one kind of file never works for another.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

from .config import get_settings
from .errors import ApiError

KINDS = ("file", "thumbnail", "preview")


def _secret() -> bytes:
    s = get_settings()
    return (s.signed_url_secret or s.jwt_secret).encode("utf-8")


def _sign(job_id, kind: str, exp: int) -> str:
    msg = f"{job_id}:{kind}:{exp}".encode("utf-8")
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def sign_params(job_id, kind: str, ttl: Optional[int] = None, now: Optional[float] = None) -> dict:
    """The exp and sig query parameters for a URL that serves `kind` of the job."""
    if kind not in KINDS:
        raise ValueError(kind)
    ttl = ttl if ttl is not None else get_settings().signed_url_ttl_seconds
    exp = int((now if now is not None else time.time()) + ttl)
    return {"exp": exp, "sig": _sign(job_id, kind, exp)}


def verify_params(job_id, kind: str, exp: Optional[int], sig: Optional[str], now: Optional[float] = None) -> None:
    """Raise 403 invalid_signature / link_expired unless the URL is genuine and still valid."""
    if exp is None or not sig or kind not in KINDS:
        raise ApiError(403, "invalid_signature", "This link is not valid")
    if not hmac.compare_digest(_sign(job_id, kind, exp), sig):
        raise ApiError(403, "invalid_signature", "This link is not valid")
    if (now if now is not None else time.time()) > exp:
        raise ApiError(403, "link_expired", "This link has expired. Ask the app for a new one.")
