"""Admin-only support endpoints: users, jobs, failed jobs and credit adjustments."""

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CreditTransaction, CreditWallet, ProcessingJob, User
from ..api_models import (AdminJobsResponse, AdminStats, AdminUsersResponse, CreditAdjustmentResponse)
from ..pagination import paginate, DEFAULT_LIMIT, MAX_LIMIT
from ..security import get_current_user, is_admin_user

router = APIRouter(prefix="/admin")
logger = logging.getLogger(__name__)


def require_admin(user_id: UUID = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not is_admin_user(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user


def _job_row(job: ProcessingJob, email: Optional[str] = None) -> dict:
    return {
        "id": str(job.id),
        "user_id": str(job.user_id) if job.user_id else None,
        "user_email": email,
        "job_type": job.job_type,
        "status": job.status,
        "input_filename": job.input_filename,
        "progress_percentage": job.progress_percentage,
        "credits_reserved": job.credits_reserved,
        "credits_consumed": job.credits_consumed,
        "error_message": job.error_message,
        "worker_id": job.worker_id,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.get("/stats", response_model=AdminStats)
def admin_stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    by_status = dict(db.query(ProcessingJob.status, func.count(ProcessingJob.id)).group_by(ProcessingJob.status).all())
    return {
        "users": db.query(func.count(User.id)).scalar(),
        "jobs_by_status": by_status,
        "credits_outstanding": float(
            db.query(func.coalesce(func.sum(CreditWallet.subscription_credits + CreditWallet.purchased_credits), 0)).scalar()
        ),
    }


@router.get("/users", response_model=AdminUsersResponse)
def admin_list_users(
    q: Optional[str] = Query(None, description="Filter by email or username"),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Users, newest first, one page at a time: pass next_cursor back as `cursor`."""
    query = db.query(User)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(User.email).like(like), func.lower(User.username).like(like)))
    total = query.count()
    users, next_cursor = paginate(query, User, cursor, limit)

    ids = [u.id for u in users]
    wallets = {w.user_id: w for w in db.query(CreditWallet).filter(CreditWallet.user_id.in_(ids)).all()} if ids else {}
    job_counts = dict(
        db.query(ProcessingJob.user_id, func.count(ProcessingJob.id))
        .filter(ProcessingJob.user_id.in_(ids)).group_by(ProcessingJob.user_id).all()
    ) if ids else {}

    return {
        "total": total,
        "next_cursor": next_cursor,
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "username": u.username,
                "auth_provider": u.auth_provider,
                "is_active": u.is_active,
                "is_admin": is_admin_user(u),
                "credits": wallets[u.id].total_credits if u.id in wallets else 0.0,
                "job_count": job_counts.get(u.id, 0),
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ],
    }


@router.get("/jobs", response_model=AdminJobsResponse)
def admin_list_jobs(
    status_filter: Optional[str] = Query(None, alias="status"),
    user_id: Optional[UUID] = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Jobs, newest first, one page at a time: pass next_cursor back as `cursor`."""
    query = db.query(ProcessingJob)
    if status_filter:
        query = query.filter(ProcessingJob.status == status_filter)
    if user_id:
        query = query.filter(ProcessingJob.user_id == user_id)
    total = query.count()
    jobs, next_cursor = paginate(query, ProcessingJob, cursor, limit)
    user_ids = {j.user_id for j in jobs if j.user_id}
    emails = dict(db.query(User.id, User.email).filter(User.id.in_(user_ids)).all()) if user_ids else {}
    return {"total": total, "next_cursor": next_cursor,
            "items": [_job_row(j, emails.get(j.user_id)) for j in jobs]}


@router.get("/jobs/failed", response_model=AdminJobsResponse)
def admin_failed_jobs(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return admin_list_jobs(status_filter="failed", user_id=None, limit=limit, cursor=cursor, admin=admin, db=db)


class CreditAdjustment(BaseModel):
    amount: float = Field(..., description="Positive adds credits, negative removes them")
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/users/{user_id}/credits", response_model=CreditAdjustmentResponse)
def admin_adjust_credits(
    user_id: UUID,
    body: CreditAdjustment,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if body.amount == 0:
        raise HTTPException(status_code=400, detail="Amount must not be 0")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    wallet = db.query(CreditWallet).filter(CreditWallet.user_id == user_id).with_for_update().first()
    if not wallet:
        wallet = CreditWallet(user_id=user_id, subscription_credits=0.0, purchased_credits=0.0)
        db.add(wallet)
        db.flush()

    before = wallet.total_credits
    if body.amount > 0:
        wallet.purchased_credits += body.amount
    else:
        if before + body.amount < 0:
            raise HTTPException(status_code=400, detail=f"User only has {before} credits")
        take = -body.amount
        from_sub = min(wallet.subscription_credits, take)
        wallet.subscription_credits -= from_sub
        wallet.purchased_credits -= take - from_sub

    tx = CreditTransaction(
        user_id=user_id,
        transaction_type="admin_adjustment",
        credit_amount=body.amount,
        balance_before=before,
        balance_after=wallet.total_credits,
        reference_id=f"admin:{admin.id}",
        description=f"Admin adjustment by {admin.email}: {body.reason}",
    )
    db.add(tx)
    db.commit()
    logger.info(
        "admin credit adjustment",
        extra={"admin_id": str(admin.id), "target_user_id": str(user_id), "amount": body.amount,
               "balance_before": before, "balance_after": wallet.total_credits},
    )
    return {
        "transaction_id": str(tx.id),
        "balance_before": before,
        "balance_after": wallet.total_credits,
    }
