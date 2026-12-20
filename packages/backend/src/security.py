"""Authentication and security utilities."""

from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from jose import JWTError, jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer
from starlette.authentication import AuthCredentials

from .config import get_settings

settings = get_settings()

# bcrypt only uses the first 72 bytes of a password; longer ones are rejected
# at the schema level so two different passwords can never share a hash.
BCRYPT_MAX_BYTES = 72

# HTTP Bearer scheme
security = HTTPBearer()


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


def create_access_token(user_id: UUID, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token.

    Args:
        user_id: User ID to encode in token
        expires_delta: Custom expiry time (default: 24 hours)

    Returns:
        JWT token string
    """
    if expires_delta is None:
        expires_delta = timedelta(hours=settings.jwt_expiry_hours)

    expire = datetime.utcnow() + expires_delta

    to_encode = {
        "sub": str(user_id),  # subject = user_id
        "exp": expire,
        "iat": datetime.utcnow(),
    }

    encoded_jwt = jwt.encode(
        to_encode,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm
    )

    return encoded_jwt


def verify_token(token: str) -> dict:
    """
    Verify and decode a JWT token.

    Args:
        token: JWT token string

    Returns:
        Decoded token payload

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm]
        )
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        return {"user_id": UUID(user_id)}
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


async def get_current_user(credentials=Depends(security)) -> UUID:
    """
    Dependency to get current authenticated user.

    Usage:
        @app.get("/profile")
        async def get_profile(user_id: UUID = Depends(get_current_user)):
            return {"user_id": user_id}

    Args:
        credentials: HTTP Bearer token from request

    Returns:
        User ID

    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials
    decoded = verify_token(token)
    return decoded["user_id"]


def is_admin_user(user) -> bool:
    """users.is_admin, or the email is listed in ADMIN_EMAILS."""
    if user is None or not user.is_active:
        return False
    admin_emails = {e.strip().lower() for e in get_settings().admin_emails}
    return bool(user.is_admin) or (user.email or "").lower() in admin_emails
