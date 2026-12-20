"""Account recovery and security: password reset, email verification and
change password. Mounted under /api/v1/auth next to the sign-in routes."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..mailer import send_mail
from ..models import AuthToken, User
from ..schemas import ChangePasswordRequest, ForgotPasswordRequest, ResetPasswordRequest, VerifyEmailRequest
from ..security import get_current_user, hash_password, verify_password
from ..models import RefreshToken


def revoke_all_refresh_tokens(db, user_id) -> None:
    """Revoke every refresh token of the account (password change, reset, sign out everywhere)."""
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    ).update({RefreshToken.revoked_at: datetime.utcnow()}, synchronize_session=False)

router = APIRouter(prefix="/auth")
logger = logging.getLogger(__name__)

PASSWORD_RESET = "password_reset"
EMAIL_VERIFY = "email_verify"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_token(db: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    """Create a new single-use token; older unused tokens of the same purpose stop working."""
    now = datetime.utcnow()
    db.query(AuthToken).filter(
        AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None)
    ).update({AuthToken.used_at: now}, synchronize_session=False)
    token = secrets.token_urlsafe(32)
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=_hash(token), expires_at=now + lifetime))
    db.commit()
    return token


def consume_token(db: Session, token: str, purpose: str) -> User:
    """Mark the token used and return its user. Fails if unknown, expired or used.
    The conditional update makes two concurrent uses succeed at most once."""
    now = datetime.utcnow()
    row = db.query(AuthToken).filter(AuthToken.token_hash == _hash(token), AuthToken.purpose == purpose).first()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"code": "invalid_token", "message": "This link is invalid or has expired. Request a new one."})
    claimed = db.query(AuthToken).filter(AuthToken.id == row.id, AuthToken.used_at.is_(None)) \
        .update({AuthToken.used_at: now}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"code": "invalid_token", "message": "This link has already been used."})
    user = db.query(User).filter(User.id == row.user_id).first()
    return user


def send_verification_email(db: Session, user: User) -> None:
    settings = get_settings()
    token = issue_token(db, user, EMAIL_VERIFY, timedelta(hours=settings.email_verify_token_hours))
    link = f"{settings.frontend_url}/#verify_token={token}"
    send_mail(
        user.email,
        "Confirm your email address",
        f"Hi {user.username or ''},\n\nConfirm your email address by opening this link:\n{link}\n\n"
        f"The link works once and expires in {settings.email_verify_token_hours} hours.",
    )


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Email a reset link. Always answers the same way so it can't be used to
    find out which emails have accounts."""
    settings = get_settings()
    user = db.query(User).filter(func.lower(User.email) == body.email.lower()).first()
    if user and user.is_active:
        token = issue_token(db, user, PASSWORD_RESET, timedelta(minutes=settings.password_reset_token_minutes))
        link = f"{settings.frontend_url}/#reset_token={token}"
        try:
            send_mail(
                user.email,
                "Reset your password",
                f"Someone asked to reset the password for your account.\n\nSet a new password here:\n{link}\n\n"
                f"The link works once and expires in {settings.password_reset_token_minutes} minutes. "
                "If you didn't ask for this, ignore this email.",
            )
        except Exception:
            logger.exception("Could not send the password reset email")
    return {"message": "If an account exists for that email, a reset link is on its way."}


@router.post("/password/reset")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Set a new password with a reset token (single use, expiring)."""
    user = consume_token(db, body.token, PASSWORD_RESET)
    if not user or not user.is_active:
        db.rollback()
        raise HTTPException(status_code=400, detail={"code": "invalid_token", "message": "This link is invalid."})
    user.password_hash = hash_password(body.new_password)
    revoke_all_refresh_tokens(db, user.id)  # a new password ends every other sign-in
    user.email_verified = True  # they proved they own the inbox
    db.commit()
    logger.info("password reset", extra={"user_id": str(user.id)})
    return {"message": "Your password has been changed. You can sign in now."}


@router.post("/password/change", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest,
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the password; the current password is required."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.password_hash:
        raise HTTPException(status_code=400, detail={
            "code": "no_password", "message": "This account signs in with Google and has no password. Use 'Forgot password' to set one."})
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail={"code": "wrong_password", "message": "Current password is incorrect"})
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail={"code": "same_password", "message": "The new password must be different"})
    user.password_hash = hash_password(body.new_password)
    revoke_all_refresh_tokens(db, user.id)  # a new password ends every other sign-in
    db.commit()
    logger.info("password changed", extra={"user_id": str(user.id)})


@router.post("/email/verify")
def verify_email(body: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = consume_token(db, body.token, EMAIL_VERIFY)
    user.email_verified = True
    db.commit()
    return {"message": "Your email address is confirmed.", "email": user.email}


@router.post("/email/verify/resend", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.email_verified:
        return {"message": "Your email address is already confirmed."}
    send_verification_email(db, user)
    return {"message": "A new confirmation link is on its way."}
