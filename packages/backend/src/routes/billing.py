"""Billing and subscription routes."""

from fastapi import APIRouter, Depends
from uuid import UUID

from ..security import get_current_user

router = APIRouter(prefix="/billing")


@router.get("/plans")
async def list_plans():
    """List available pricing plans. (TODO: Implement)"""
    return {"message": "List plans - TODO"}


@router.get("/subscription")
async def get_subscription(
    user_id: UUID = Depends(get_current_user),
):
    """Get user's subscription. (TODO: Implement)"""
    return {"message": "Get subscription - TODO"}


@router.get("/credits")
async def get_credits(
    user_id: UUID = Depends(get_current_user),
):
    """Get user's credit wallet. (TODO: Implement)"""
    return {"message": "Get credits - TODO"}


@router.get("/credits/transactions")
async def list_transactions(
    user_id: UUID = Depends(get_current_user),
):
    """List credit transactions. (TODO: Implement)"""
    return {"message": "List transactions - TODO"}
