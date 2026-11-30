"""Media upload and management routes."""

from fastapi import APIRouter, Depends
from uuid import UUID

from ..db import get_db
from ..security import get_current_user

router = APIRouter(prefix="/media")


@router.get("")
async def list_media(
    user_id: UUID = Depends(get_current_user),
):
    """List user's media files. (TODO: Implement)"""
    return {"message": "List media - TODO"}


@router.post("/upload")
async def request_upload_url(
    user_id: UUID = Depends(get_current_user),
):
    """Request signed upload URL. (TODO: Implement)"""
    return {"message": "Request upload URL - TODO"}


@router.post("/upload/complete")
async def complete_upload(
    user_id: UUID = Depends(get_current_user),
):
    """Confirm file upload completed. (TODO: Implement)"""
    return {"message": "Complete upload - TODO"}
