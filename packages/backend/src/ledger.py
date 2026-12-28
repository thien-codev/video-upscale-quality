"""Credit wallet changes that always write a ledger row."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from .models import CreditTransaction, CreditWallet


def get_wallet_for_update(db: Session, user_id) -> CreditWallet:
    """The user's wallet, row-locked on databases that support it; created if missing."""
    wallet = db.query(CreditWallet).filter(CreditWallet.user_id == user_id).with_for_update().first()
    if wallet is None:
        wallet = CreditWallet(user_id=user_id, subscription_credits=0.0, purchased_credits=0.0)
        db.add(wallet)
        db.flush()
    return wallet


def add_credits(
    db: Session,
    user_id,
    amount: float,
    transaction_type: str,
    *,
    bucket: str = "purchased",
    reference_id: Optional[str] = None,
    description: Optional[str] = None,
    job_id=None,
) -> CreditTransaction:
    """Add credits to the wallet (bucket 'purchased' or 'subscription') and record it.
    The caller commits."""
    wallet = get_wallet_for_update(db, user_id)
    before = wallet.total_credits
    if bucket == "subscription":
        wallet.subscription_credits = round(wallet.subscription_credits + amount, 2)
    else:
        wallet.purchased_credits = round(wallet.purchased_credits + amount, 2)
    tx = CreditTransaction(
        user_id=user_id,
        job_id=job_id,
        transaction_type=transaction_type,
        credit_amount=amount,
        balance_before=before,
        balance_after=wallet.total_credits,
        reference_id=reference_id,
        description=description,
    )
    db.add(tx)
    return tx


def refund_job(db: Session, job, reason: str) -> bool:
    """Give a job's reserved credits back, exactly once.

    The wallet row is locked first, then we look for an existing 'refund' row
    for this job, so a cancel and a worker failure racing each other still
    refund once. Returns True if a refund was written. The caller commits."""
    job.credits_consumed = 0.0
    if not job.user_id or not job.credits_reserved or job.credits_reserved <= 0:
        return False
    wallet = get_wallet_for_update(db, job.user_id)
    already = db.query(CreditTransaction.id).filter(
        CreditTransaction.job_id == job.id, CreditTransaction.transaction_type == "refund"
    ).first()
    if already:
        return False
    before = wallet.total_credits
    amount = round(job.credits_reserved, 2)
    split = (job.config or {}).get("credit_split") if isinstance(job.config, dict) else None
    if split and round(split.get("subscription", 0) + split.get("purchased", 0), 2) == amount:
        back_sub, back_purchased = split["subscription"], split["purchased"]
    else:  # jobs created before the split was recorded
        back_sub, back_purchased = amount, 0.0
    wallet.subscription_credits = round(wallet.subscription_credits + back_sub, 2)
    wallet.purchased_credits = round(wallet.purchased_credits + back_purchased, 2)
    db.add(CreditTransaction(
        user_id=job.user_id,
        job_id=job.id,
        transaction_type="refund",
        credit_amount=amount,
        balance_before=before,
        balance_after=wallet.total_credits,
        description=f"Refunded {amount} credits: {reason}",
    ))
    db.flush()
    return True
