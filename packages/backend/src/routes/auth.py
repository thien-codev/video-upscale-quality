"""Authentication routes: username/password and Google sign-in."""

import hashlib
import logging
import secrets
import time
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlencode
from uuid import UUID, uuid4

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jose import jwt as jose_jwt
from jose import JWTError
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..ratelimit import limit_by_ip
from ..models import User, CreditWallet, CreditTransaction, Device, RefreshToken
from ..oidc import APPLE_ISSUER, GOOGLE_ISSUERS as OIDC_GOOGLE_ISSUERS, verify_id_token
from ..schemas import (
    AuthConfigResponse,
    UserRegisterRequest,
    UserLoginRequest,
    TokenResponse,
    UserResponse,
    RefreshRequest,
    LogoutRequest,
    GoogleTokenRequest,
    AppleSignInRequest,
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
OAUTH_APP_REDIRECT_COOKIE = "google_oauth_app_redirect"


def _token_response(db: Session, user: User, family_id: Optional[UUID] = None) -> TokenResponse:
    """A new access + refresh token pair. A refresh token starts a new family unless
    one is given (rotation keeps the family)."""
    settings = get_settings()
    refresh, row = issue_refresh_token(db, user.id, family_id)
    session_id = row.family_id  # the access token is tied to this sign-in: logout ends both
    db.commit()
    return TokenResponse(
        access_token=create_access_token(user.id, session_id=session_id),
        token_type="bearer",
        expires_in=settings.jwt_access_minutes * 60,
        refresh_token=refresh,
        refresh_expires_in=settings.refresh_token_days * 86400,
    )


def _hash_refresh(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_refresh_token(db: Session, user_id: UUID, family_id: Optional[UUID] = None) -> tuple[str, RefreshToken]:
    """Create a refresh token row (only its hash is stored). The caller commits."""
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    row = RefreshToken(
        user_id=user_id,
        family_id=family_id or uuid4(),
        token_hash=_hash_refresh(token),
        expires_at=datetime.utcnow() + timedelta(days=settings.refresh_token_days),
    )
    db.add(row)
    db.flush()
    return token, row


def _revoke_family(db: Session, family_id: UUID) -> None:
    db.query(RefreshToken).filter(
        RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)
    ).update({RefreshToken.revoked_at: datetime.utcnow()}, synchronize_session=False)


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


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(limit_by_ip("auth", "rate_limit_auth_per_minute"))])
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
    try:
        db.flush()  # assigns user.id; the unique constraints decide a race between two identical registrations
        _grant_welcome_credits(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(User).filter(func.lower(User.email) == email).first():
            raise ApiError(409, "email_taken", "User with this email already exists")
        raise ApiError(409, "username_taken", "Username already taken")
    db.refresh(user)

    try:
        from .account import send_verification_email
        send_verification_email(db, user)
    except Exception:
        logger.exception("Could not send the verification email")

    return _token_response(db, user)


@router.post("/login", response_model=TokenResponse,
             dependencies=[Depends(limit_by_ip("auth", "rate_limit_auth_per_minute"))])
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """Login with username (or email) and password. Returns a JWT access token."""
    ident = request.identifier.strip().lower()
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

    return _token_response(db, user)


def get_or_create_apple_user(db: Session, claims: dict, first_name: Optional[str] = None,
                             last_name: Optional[str] = None) -> User:
    """Find the user by Apple subject; else link to an account with the same verified email; else
    create one. Apple's private relay address (xxx@privaterelay.appleid.com) is a real inbox that
    forwards to the person, so it is stored as the account email like any other."""
    sub = str(claims["sub"])
    email = (claims.get("email") or "").lower() or None
    email_verified = claims.get("email_verified") in (True, "true")

    user = db.query(User).filter(User.apple_sub == sub).first()
    if user:
        return user  # later tokens may carry no email at all

    if email is None:
        raise ApiError(400, "email_missing", "Apple did not share an email address for this sign-in. "
                       "Remove the app under Settings > Apple ID > Sign in with Apple and try again.")
    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing:
        if not email_verified:
            raise ApiError(403, "email_not_verified", "Your Apple email is not verified")
        existing.apple_sub = sub
        _take_over_unverified(db, existing)
        existing.email_verified = True
        db.commit()
        return existing

    name = "".join(c for c in f"{first_name or ''}{last_name or ''}" if c.isalnum())
    user = User(
        email=email,
        username=_unique_username(db, f"{name}@x" if name else email),
        password_hash=None,
        apple_sub=sub,
        auth_provider="apple",
        email_verified=email_verified,
    )
    return _insert_social_user(db, user, lookup=lambda: db.query(User).filter(User.apple_sub == sub).first())


def _insert_social_user(db: Session, user: User, lookup) -> User:
    """Insert a user created by a social sign-in. Two simultaneous first sign-ins race on the unique
    constraints: the loser rolls back and gets the winner's account instead of a 500."""
    db.add(user)
    try:
        db.flush()
        _grant_welcome_credits(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = lookup() or db.query(User).filter(func.lower(User.email) == (user.email or "").lower()).first()
        if winner is None:
            raise ApiError(409, "account_conflict", "Could not create the account. Please try again.")
        return winner
    db.refresh(user)
    return user


def _take_over_unverified(db: Session, existing: User) -> None:
    """A provider has just proved ownership of this email. If the account that holds it never verified
    the address, whoever registered it may be a squatter (pre-registration hijack): drop their password
    and end every session they have, so only the real owner (via the provider) can use the account."""
    if existing.email_verified:
        return
    if existing.password_hash:
        existing.password_hash = None
    db.query(RefreshToken).filter(RefreshToken.user_id == existing.id, RefreshToken.revoked_at.is_(None)).update(
        {RefreshToken.revoked_at: datetime.utcnow()}, synchronize_session=False)
    logger.warning("unverified account taken over by provider sign-in", extra={"user_id": str(existing.id)})


def _sign_in_response(db: Session, user: User) -> TokenResponse:
    if not user.is_active:
        raise ApiError(403, "account_disabled", "User account is disabled")
    return _token_response(db, user)


@router.post("/google/token", response_model=TokenResponse,
             dependencies=[Depends(limit_by_ip("auth", "rate_limit_auth_per_minute"))])
def google_native_sign_in(body: GoogleTokenRequest, db: Session = Depends(get_db)):
    """Sign in with the ID token from the Google Sign-In SDK (iOS or Android). The signature is checked
    against Google's keys and the token must have been issued to one of this app's client IDs."""
    settings = get_settings()
    claims = verify_id_token(
        body.id_token, jwks_url=settings.google_jwks_url, issuers=OIDC_GOOGLE_ISSUERS, nonce=body.nonce,
        audiences=[settings.google_client_id, settings.google_ios_client_id, settings.google_android_client_id])
    if not claims.get("email"):
        raise ApiError(400, "email_missing", "Google did not share an email address")
    try:
        user = get_or_create_google_user(db, claims)
    except PermissionError:
        raise ApiError(403, "email_not_verified", "Your Google email is not verified")
    return _sign_in_response(db, user)


@router.post("/apple", response_model=TokenResponse,
             dependencies=[Depends(limit_by_ip("auth", "rate_limit_auth_per_minute"))])
def apple_sign_in(body: AppleSignInRequest, db: Session = Depends(get_db)):
    """Sign in with the identity token from Sign in with Apple. Required by the App Store when the
    app offers other social sign-in. Verified against Apple's keys; audience must be APPLE_CLIENT_IDS."""
    settings = get_settings()
    claims = verify_id_token(body.identity_token, jwks_url=settings.apple_jwks_url, issuers=(APPLE_ISSUER,),
                             audiences=settings.apple_client_ids, nonce=body.nonce)
    user = get_or_create_apple_user(db, claims, body.first_name, body.last_name)
    return _sign_in_response(db, user)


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


@router.post("/refresh", response_model=TokenResponse,
             dependencies=[Depends(limit_by_ip("auth", "rate_limit_auth_per_minute"))])
def refresh_tokens(body: RefreshRequest, db: Session = Depends(get_db)):
    """Exchange a refresh token for a new access + refresh pair. The old refresh
    token stops working at once. Reusing an old one revokes its whole family
    (every device that got it must sign in again)."""
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash_refresh(body.refresh_token)).first()
    if row is None:
        raise ApiError(401, "invalid_refresh_token", "This sign-in has ended. Please sign in again.")
    if row.used_at is not None or row.revoked_at is not None:
        _revoke_family(db, row.family_id)
        db.commit()
        logger.warning("refresh token reuse detected; family revoked", extra={"user_id": str(row.user_id)})
        raise ApiError(401, "refresh_token_reused", "This sign-in has ended. Please sign in again.")
    if row.expires_at < datetime.utcnow():
        raise ApiError(401, "refresh_token_expired", "This sign-in has expired. Please sign in again.")

    # Claim the token atomically so two concurrent refreshes cannot both succeed
    claimed = db.query(RefreshToken).filter(
        RefreshToken.id == row.id, RefreshToken.used_at.is_(None), RefreshToken.revoked_at.is_(None)
    ).update({RefreshToken.used_at: datetime.utcnow()}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise ApiError(401, "refresh_token_reused", "This sign-in has ended. Please sign in again.")

    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None or not user.is_active:
        db.commit()
        raise ApiError(401, "invalid_refresh_token", "This sign-in has ended. Please sign in again.")
    return _token_response(db, user, family_id=row.family_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: LogoutRequest, db: Session = Depends(get_db)):
    """Sign out this device: its refresh token (and every token rotated from it) stops
    working. Idempotent: an unknown or missing token still returns 204."""
    if body.refresh_token:
        row = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash_refresh(body.refresh_token)).first()
        if row is not None:
            _revoke_family(db, row.family_id)
            if body.device_token:  # this phone must not get the signed-out account's pushes
                db.query(Device).filter(Device.token == body.device_token, Device.user_id == row.user_id).delete(
                    synchronize_session=False)
            db.commit()


@router.post("/logout/all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sign out every device: revoke all refresh tokens of the account."""
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    ).update({RefreshToken.revoked_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()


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


def _frontend_redirect(fragment: dict, app_redirect: Optional[str] = None) -> RedirectResponse:
    """Send the browser back to the frontend, or to the mobile app's deep link when the
    sign-in was started with `app_redirect`. Web: data goes in the URL fragment so it never
    reaches server logs. Deep link: data goes in the query (a custom scheme is never sent
    to a server, and Android can drop fragments)."""
    settings = get_settings()
    if app_redirect and app_redirect in settings.app_deep_links:
        sep = "&" if "?" in app_redirect else "?"
        location = f"{app_redirect}{sep}{urlencode(fragment)}"
    else:
        location = f"{settings.frontend_url}/#{urlencode(fragment)}"
    resp = RedirectResponse(location, status_code=status.HTTP_302_FOUND)
    resp.delete_cookie(OAUTH_STATE_COOKIE, path="/auth/google")
    resp.delete_cookie(OAUTH_APP_REDIRECT_COOKIE, path="/auth/google")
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
        _take_over_unverified(db, existing)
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
    return _insert_social_user(db, user, lookup=lambda: db.query(User).filter(User.google_sub == sub).first())


@google_router.get("/login", status_code=302, response_class=RedirectResponse,
                   responses={302: {"description": "Redirect to the Google consent screen (or the app deep link)"}})
def google_login(app_redirect: Optional[str] = None):
    """Start Google sign-in: redirect to Google's consent screen.

    Mobile apps pass `app_redirect` (an exact URI from APP_DEEP_LINKS, e.g.
    upscale://auth/callback) to get the tokens on a deep link instead of the web frontend."""
    settings = _require_google_config()
    if app_redirect is not None and app_redirect not in settings.app_deep_links:
        raise ApiError(400, "invalid_redirect", "This app redirect is not allowed")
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
    if app_redirect:
        resp.set_cookie(OAUTH_APP_REDIRECT_COOKIE, app_redirect, max_age=600, httponly=True, samesite="lax",
                        secure=settings.google_redirect_uri.startswith("https://"), path="/auth/google")
    return resp


@google_router.get("/callback", status_code=302, response_class=RedirectResponse,
                   responses={302: {"description": "Redirect to the web frontend or the app deep link with the tokens"}})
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
    app_redirect = request.cookies.get(OAUTH_APP_REDIRECT_COOKIE)

    if error:
        return _frontend_redirect({"auth_error": f"Google sign-in was cancelled ({error})"}, app_redirect)

    expected_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return _frontend_redirect({"auth_error": "Google sign-in failed: invalid state. Please try again."}, app_redirect)
    if not code:
        return _frontend_redirect({"auth_error": "Google sign-in failed: missing code."}, app_redirect)

    try:
        claims = _exchange_code_for_claims(code, settings)
    except (ValueError, requests.RequestException) as e:
        logger.warning("Google sign-in failed: %s", e)
        return _frontend_redirect({"auth_error": "Google sign-in failed. Please try again."}, app_redirect)

    try:
        user = get_or_create_google_user(db, claims)
    except PermissionError:
        return _frontend_redirect({"auth_error": "Your Google email is not verified."}, app_redirect)

    if not user.is_active:
        return _frontend_redirect({"auth_error": "User account is disabled"}, app_redirect)

    token = _token_response(db, user)
    return _frontend_redirect({"access_token": token.access_token, "expires_in": token.expires_in,
                               "refresh_token": token.refresh_token}, app_redirect)
