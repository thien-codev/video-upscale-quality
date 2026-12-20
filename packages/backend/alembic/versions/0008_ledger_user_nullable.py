"""credit_transactions.user_id and payments.user_id become nullable: financial rows
are kept, anonymized, when an account is deleted (issue #26)

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("credit_transactions", "payments"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=True)


def downgrade() -> None:
    for table in ("credit_transactions", "payments"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=False)
