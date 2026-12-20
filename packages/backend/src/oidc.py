"""Verify OpenID Connect ID tokens from native sign-in SDKs (issue #15).

Unlike the browser redirect flow, where the token arrives straight from Google over TLS,
a native app hands the server a token it got on the phone. Anyone can send anything, so
the signature is checked against the provider's published keys (JWKS), together with the
issuer, the audience (must be one of OUR client IDs), expiry and, if given, the nonce.
Only RS256 is accepted, never "none" or a symmetric algorithm.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from typing import Iterable, Optional

import requests
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from .errors import ApiError

logger = logging.getLogger(__name__)

GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
APPLE_ISSUER = "https://appleid.apple.com"
JWKS_TTL_SECONDS = 3600

_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def fetch_jwks(url: str, force: bool = False) -> list[dict]:
    """The provider's signing keys, cached for an hour (and refetched once when a key id is unknown)."""
    with _lock:
        cached = _cache.get(url)
        if cached and not force and time.time() - cached[0] < JWKS_TTL_SECONDS:
            return cached[1]
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    keys = resp.json()["keys"]
    with _lock:
        _cache[url] = (time.time(), keys)
    return keys


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _invalid(message: str = "The sign-in token is not valid") -> ApiError:
    return ApiError(401, "invalid_id_token", message)


def verify_id_token(token: str, *, jwks_url: str, issuers: Iterable[str], audiences: Iterable[str],
                    nonce: Optional[str] = None) -> dict:
    """Return the claims of a genuine, unexpired ID token issued to one of `audiences`; raise 401 invalid_id_token."""
    audiences = [a for a in audiences if a]
    if not audiences:
        raise ApiError(503, "sign_in_not_configured", "This sign-in method is not configured on the server")
    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        raise _invalid()
    if header.get("alg") != "RS256" or not header.get("kid"):
        raise _invalid()

    try:
        keys = fetch_jwks(jwks_url)
        key = next((k for k in keys if k.get("kid") == header["kid"]), None)
        if key is None:  # the provider may have rotated its keys since we cached them
            key = next((k for k in fetch_jwks(jwks_url, force=True) if k.get("kid") == header["kid"]), None)
    except (requests.RequestException, KeyError, ValueError) as e:
        logger.error("could not fetch signing keys from %s: %s", jwks_url, e)
        raise ApiError(503, "sign_in_unavailable", "Could not verify the sign-in token right now. Try again.")
    if key is None:
        raise _invalid()

    issuers = list(issuers)
    claims = None
    last_error: Optional[Exception] = None
    for audience in audiences:
        try:
            claims = jwt.decode(token, key, algorithms=["RS256"], audience=audience,
                                options={"verify_iss": False, "verify_at_hash": False})
            break
        except ExpiredSignatureError:
            raise ApiError(401, "invalid_id_token", "The sign-in token has expired. Sign in again.")
        except JWTError as e:
            last_error = e
    if claims is None:
        logger.info("id token rejected: %s", last_error)
        raise _invalid()
    if claims.get("iss") not in issuers:
        raise _invalid()
    if not claims.get("sub"):
        raise _invalid()
    if nonce is not None:
        got = claims.get("nonce")
        # Apple/Google SDKs may send the nonce as given or as its SHA-256 hex digest
        expected = {nonce, hashlib.sha256(nonce.encode("utf-8")).hexdigest()}
        if not got or not any(secrets.compare_digest(str(got), e) for e in expected):
            raise _invalid("The sign-in token does not match this request")
    return claims
