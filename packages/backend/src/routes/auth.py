"""Authentication routes: username/password and Google sign-in."""

import logging
import secrets
import time
from typing import Optional
from urllib.parse import urlencode
from uuid import UUID

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jose import jwt as jose_jwt
from jose import JWTError
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..models import User, CreditWallet, CreditTransaction
from ..schemas import (
    AuthConfigResponse,
    UserRegisterRequest,
    UserLoginRequest,
    TokenResponse,
    UserResponse,
)
from ..security import hash_password, verify_password, create_access_token, get_current_user, is_admin_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth")
# Google redirects the browser here, so it lives outside /api/v1:
# http://localhost:5001/auth/google/callback
google_router = APIRouter(prefix="/auth/google", tags=["auth"])

WELCOME_CREDITS = 30.0

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
OAUTH_STATE_COOKIE = "google_oauth_state"


def _token_response(user: User) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user.id),
        token_type="bearer",
        expires_in=settings.jwt_expiry_hours * 3600,
    )


def _grant_welcome_credits(db: Session, user: User) -> None:
    """Create the wallet with the welcome credits and its ledger row."""
    db.add(CreditWallet(
        user_id=user.id,
        subscription_credits=WELCOME_CREDITS,
        purchased_credits=0.0,
    ))
    db.add(CreditTransaction(
        user_id=user.id,
        transaction_type="grant",
        credit_amount=WELCOME_CREDITS,
        balance_before=0.0,
        balance_after=WELCOME_CREDITS,
        description="Welcome bonus: Free upscaling credits",
    ))


# ---------------------------------------------------------------------------
# Username / password
# ---------------------------------------------------------------------------

@router.get("/config", response_model=AuthConfigResponse)
def auth_config():
    """Which sign-in methods the frontend should show."""
    settings = get_settings()
    return AuthConfigResponse(google=bool(settings.google_client_id and settings.google_client_secret))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(request: UserRegisterRequest, db: Session = Depends(get_db)):
    """
    Register a new user with username, email and password.

    The password is stored only as a bcrypt hash. New users get 30 welcome credits.
    """
    email = request.email.lower()
    username = request.username.strip()

    if db.query(User).filter(func.lower(User.email) == email).first():
        raise ApiError(409, "email_taken", "User with this email already exists")
    if db.query(User).filter(func.lower(User.username) == username.lower()).first():
        raise ApiError(409, "username_taken", "Username already taken")

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(request.password),
        auth_provider="password",
    )
    db.add(user)
    db.flush()  # assigns user.id
    _grant_welcome_credits(db, user)
    db.commit()
    db.refresh(user)

    try:
        from .account import send_verification_email
        send_verification_email(db, user)
    except Exception:
        logger.exception("Could not send the verification email")

    return _token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """Login with username (or email) and password. Returns a JWT access token."""
    ident = request.identifier.lower()
    user = (
        db.query(User)
        .filter(or_(func.lower(User.username) == ident, func.lower(User.email) == ident))
        .first()
    )

    # Same error for unknown user, wrong password, and Google-only accounts
    if not user or not verify_password(request.password, user.password_hash):
        raise ApiError(401, "invalid_credentials", "Invalid username or password")

    if not user.is_active:
        raise ApiError(403, "account_disabled", "User account is disabled")

    return _token_response(user)


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get current user profile. Requires a valid JWT in the Authorization header."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    profile = UserResponse.model_validate(user)
    profile.is_admin = is_admin_user(user)
    wallet = db.query(CreditWallet).filter(CreditWallet.user_id == user.id).first()
    if wallet:
        profile.subscription_credits = wallet.subscription_credits
        profile.purchased_credits = wallet.purchased_credits
        profile.total_credits = wallet.total_credits
    return profile


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user_id: UUID = Depends(get_current_user)):
    """
    Logout user.

    JWT tokens are stateless; this endpoint is mainly for frontend cleanup.
    """
    # TODO: Implement token blacklist in Redis for immediate logout
    pass


# ---------------------------------------------------------------------------
# Google sign-in (OAuth 2.0 authorization code flow + OpenID Connect)
# ---------------------------------------------------------------------------

def _require_google_config():
    settings = get_settings()
    if not (settings.google_client_id and settings.google_client_secret):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)",
        )
    return settings


def _frontend_redirect(fragment: dict) -> RedirectResponse:
    """Send the browser back to the frontend. Data goes in the URL fragment so it
    never reaches server logs."""
    settings = get_settings()
    resp = RedirectResponse(f"{settings.frontend_url}/#{urlencode(fragment)}", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie(OAUTH_STATE_COOKIE, path="/auth/google")
    return resp


def _exchange_code_for_claims(code: str, settings) -> dict:
    """Exchange the authorization code at Google's token endpoint and return the
    validated ID token claims."""
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if resp.status_code != 200:
        raise ValueError(f"token exchange failed with HTTP {resp.status_code}")

    id_token = resp.json().get("id_token")
    if not id_token:
        raise ValueError("no id_token in token response")

    # The ID token came straight from Google's token endpoint over TLS, so per
    # OpenID Connect Core 3.1.3.7 the TLS server check stands in for the
    # signature check. We still validate issuer, audience and expiry.
    try:
        claims = jose_jwt.get_unverified_claims(id_token)
    except JWTError as e:
        raise ValueError("malformed id_token") from e

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise ValueError("unexpected issuer")
    aud = claims.get("aud")
    if aud != settings.google_client_id and not (isinstance(aud, list) and settings.google_client_id in aud):
        raise ValueError("audience mismatch")
    if int(claims.get("exp", 0)) < time.time():
        raise ValueError("id_token expired")
    if not claims.get("sub") or not claims.get("email"):
        raise ValueError("id_token missing sub or email")
    return claims


def _unique_username(db: Session, email: str) -> Optional[str]:
    base = "".join(c for c in email.split("@")[0] if c.isalnum() or c in "_.-")[:40] or "user"
    candidate = base
    for _ in range(5):
        if not db.query(User).filter(func.lower(User.username) == candidate.lower()).first():
            return candidate
        candidate = f"{base}-{secrets.token_hex(2)}"
    return None


def get_or_create_google_user(db: Session, claims: dict) -> User:
    """Find the user by Google subject ID; link a verified email to an existing
    account; otherwise create a new user with welcome credits."""
    sub = str(claims["sub"])
    email = str(claims["email"]).lower()
    email_verified = claims.get("email_verified") in (True, "true")
    # Get profile picture from claims if available
    picture_url = claims.get("picture")

    user = db.query(User).filter(User.google_sub == sub).first()
    if user:
        if email_verified and user.email != email and not db.query(User).filter(User.email == email).first():
            user.email = email
        if picture_url:
            user.profile_picture_url = picture_url
        db.commit()
        return user

    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing:
        if not email_verified:
            raise PermissionError("email not verified by Google")
        existing.google_sub = sub
        existing.email_verified = True
        if picture_url:
            existing.profile_picture_url = picture_url
        db.commit()
        return existing

    user = User(
        email=email,
        username=_unique_username(db, email),
        password_hash=None,
        google_sub=sub,
        auth_provider="google",
        profile_picture_url=picture_url,
        email_verified=email_verified,
    )
    db.add(user)
    db.flush()
    _grant_welcome_credits(db, user)
    db.commit()
    db.refresh(user)
    return user


@google_router.get("/login")
def google_login():
    """Start Google sign-in: redirect to Google's consent screen."""
    settings = _require_google_config()
    state = secrets.token_urlsafe(32)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    resp = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}", status_code=status.HTTP_302_FOUND)
    resp.set_cookie(
        OAUTH_STATE_COOKIE,
        state,
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=settings.google_redirect_uri.startswith("https://"),
        path="/auth/google",
    )
    return resp


@google_router.get("/callback")
def google_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Google redirects here. Verify state, exchange the code, save/link the user,
    and send the browser back to the frontend with an access token."""
    settings = _require_google_config()

    if error:
        return _frontend_redirect({"auth_error": f"Google sign-in was cancelled ({error})"})

    expected_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return _frontend_redirect({"auth_error": "Google sign-in failed: invalid state. Please try again."})
    if not code:
        return _frontend_redirect({"auth_error": "Google sign-in failed: missing code."})

    try:
        claims = _exchange_code_for_claims(code, settings)
    except (ValueError, requests.RequestException) as e:
        logger.warning("Google sign-in failed: %s", e)
        return _frontend_redirect({"auth_error": "Google sign-in failed. Please try again."})

    try:
        user = get_or_create_google_user(db, claims)
    except PermissionError:
        return _frontend_redirect({"auth_error": "Your Google email is not verified."})

    if not user.is_active:
        return _frontend_redirect({"auth_error": "User account is disabled"})

    token = _token_response(user)
    return _frontend_redirect({"access_token": token.access_token, "expires_in": token.expires_in})
