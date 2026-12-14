"""Authentication routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User, CreditWallet, CreditTransaction
from ..schemas import UserRegisterRequest, UserLoginRequest, TokenResponse, UserResponse
from ..security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: UserRegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Register a new user.

    - **email**: Unique email address
    - **password**: At least 8 characters, 1 uppercase letter, 1 digit
    - **username**: Optional unique username
    """
    # Check if user already exists
    existing_user = db.query(User).filter(User.email == request.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )

    if request.username:
        existing_username = db.query(User).filter(User.username == request.username).first()
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already taken",
            )

    # Create new user
    hashed_password = hash_password(request.password)
    new_user = User(
        email=request.email,
        username=request.username,
        password_hash=hashed_password,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Give free credits to new user (30 credits = enough for 2x upscale of 2MB image, 2 times)
    # Calculation: (Base:10 + FileSize:1 + Scale:4) × 2 jobs = 30 credits
    free_credits = 30.0
    credit_wallet = CreditWallet(
        user_id=new_user.id,
        subscription_credits=free_credits,
        purchased_credits=0.0,
    )
    db.add(credit_wallet)

    # Create transaction record for free credits
    transaction = CreditTransaction(
        user_id=new_user.id,
        transaction_type="grant",
        credit_amount=free_credits,
        description="Welcome bonus: Free upscaling credits",
    )
    db.add(transaction)
    db.commit()

    # Create access token
    access_token = create_access_token(new_user.id)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=86400,  # 24 hours in seconds
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: UserLoginRequest,
    db: Session = Depends(get_db),
):
    """
    Login with email and password.

    Returns JWT access token.
    """
    # Find user
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Verify password
    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    # Create access token
    access_token = create_access_token(user.id)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=86400,  # 24 hours in seconds
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    user_id: UUID = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get current user profile.

    Requires valid JWT token in Authorization header.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user_id: UUID = Depends(get_current_user)):
    """
    Logout user.

    Note: JWT tokens are stateless. This endpoint is mainly for frontend cleanup.
    Token will still be valid until expiry. For stronger logout, implement token blacklist.
    """
    # TODO: Implement token blacklist in Redis for immediate logout
    pass
