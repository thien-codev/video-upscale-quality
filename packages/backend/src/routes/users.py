"""User profile routes."""

from fastapi import APIRouter, Depends
from uuid import UUID

from ..security import get_current_user

router = APIRouter(prefix="/users")


@router.get("/profile")
async def get_profile(
    user_id: UUID = Depends(get_current_user),
):
    """Get user profile. (TODO: Implement)"""
    return {"message": "Get profile - TODO"}


@router.put("/profile")
async def update_profile(
    user_id: UUID = Depends(get_current_user),
):
    """Update user profile. (TODO: Implement)"""
    return {"message": "Update profile - TODO"}
