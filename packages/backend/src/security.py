"""Authentication and security utilities."""

from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError
import bcrypt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .errors import ApiError

settings = get_settings()

# bcrypt only uses the first 72 bytes of a password; longer ones are rejected
# at the schema level so two different passwords can never share a hash.
BCRYPT_MAX_BYTES = 72

# HTTP Bearer scheme. auto_error=False so a missing header gets our 401 shape.
security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using bcrypt (salted, cost 12)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    """Verify a password against its bcrypt hash. Accounts without a password never match."""
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def safe_equal(a: str, b: str) -> bool:
    """Constant-time string comparison."""
    import hmac

    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def create_access_token(user_id: UUID, expires_delta: Optional[timedelta] = None,
                        session_id: Optional[UUID] = None) -> str:
    """
    Create a JWT access token.

    Args:
        user_id: User ID to encode in token
        expires_delta: Custom expiry time (default: jwt_access_minutes)
        session_id: the refresh-token family this sign-in belongs to ("sid" claim). Logout revokes the
            family, which ends the access token at once (see authenticate_token).

    Returns:
        JWT token string
    """
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.jwt_access_minutes)

    expire = datetime.utcnow() + expires_delta

    to_encode = {
        "sub": str(user_id),  # subject = user_id
        "exp": expire,
        "iat": datetime.utcnow(),
        "typ": "access",
    }
    if session_id is not None:
        to_encode["sid"] = str(session_id)

    encoded_jwt = jwt.encode(
        to_encode,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm
    )

    return encoded_jwt


UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def _auth_error(code: str, message: str) -> ApiError:
    """401 in the shared shape, with the Bearer challenge header clients expect."""
    return ApiError(401, code, message, headers=UNAUTHORIZED_HEADERS)


def decode_access_token(token: str) -> dict:
    """Decode and check an access token. Raises 401 token_expired or invalid_token."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except ExpiredSignatureError:
        raise _auth_error("token_expired", "Your session has expired. Refresh the token or sign in again.")
    except JWTError:
        raise _auth_error("invalid_token", "Invalid access token")
    if payload.get("typ", "access") != "access" or not payload.get("sub"):
        raise _auth_error("invalid_token", "Invalid access token")
    try:
        payload["user_id"] = UUID(str(payload["sub"]))
    except ValueError:
        raise _auth_error("invalid_token", "Invalid access token")
    return payload


def verify_token(token: str) -> dict:
    """Decode an access token and return {"user_id": UUID, ...claims}. Raises 401."""
    return decode_access_token(token)


def authenticate_token(token: str, db: Session) -> UUID:
    """Full check of an access token: signature, expiry, user exists and is active, and the sign-in
    session (refresh-token family in the "sid" claim) is still alive: logout, logout/all, a password
    change or reuse detection revoke it, and the access token stops working immediately.
    Tokens without "sid" (issued before this check existed) stay valid until they expire."""
    from .models import RefreshToken, User  # avoid import cycle at module load

    claims = decode_access_token(token)
    user = db.query(User).filter(User.id == claims["user_id"]).first()
    if user is None:
        raise _auth_error("invalid_token", "This account no longer exists")
    if not user.is_active:
        raise ApiError(403, "account_disabled", "User account is disabled")
    sid = claims.get("sid")
    if sid:
        try:
            family = UUID(str(sid))
        except ValueError:
            raise _auth_error("invalid_token", "Invalid access token")
        alive = db.query(RefreshToken.id).filter(
            RefreshToken.family_id == family, RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
        ).first()
        if alive is None:
            raise _auth_error("session_revoked", "You have been signed out. Please sign in again.")
    return user.id


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> UUID:
    """The signed-in user's id. Every protected route depends on this.

    401 codes: not_authenticated (no or non-Bearer header), token_expired,
    invalid_token, session_revoked."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _auth_error("not_authenticated", "Sign in to use this endpoint")
    return authenticate_token(credentials.credentials, db)


def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> Optional[UUID]:
    """None for guests (no Authorization header). A header that is present but
    invalid or expired is a 401, never a silent guest."""
    if not request.headers.get("authorization"):
        return None
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _auth_error("invalid_token", "Authorization header must be 'Bearer <token>'")
    return authenticate_token(credentials.credentials, db)


def is_admin_user(user) -> bool:
    """users.is_admin, or the email is listed in ADMIN_EMAILS *and* the owner proved the address
    (email_verified). Without the second condition anyone could register an admin's address first."""
    if user is None or not user.is_active:
        return False
    if user.is_admin:
        return True
    admin_emails = {e.strip().lower() for e in get_settings().admin_emails}
    return bool(user.email_verified) and (user.email or "").lower() in admin_emails
