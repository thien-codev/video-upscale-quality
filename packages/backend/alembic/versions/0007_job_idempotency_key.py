"""processing_jobs.idempotency_key, unique per user (issue #28)

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.add_column(sa.Column("idempotency_key", sa.String(length=255), nullable=True))
    op.create_index("uq_jobs_user_idempotency", "processing_jobs", ["user_id", "idempotency_key"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_jobs_user_idempotency", table_name="processing_jobs")
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.drop_column("idempotency_key")
