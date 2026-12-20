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
        wallet.subscription_credits += amount
    else:
        wallet.purchased_credits += amount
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
