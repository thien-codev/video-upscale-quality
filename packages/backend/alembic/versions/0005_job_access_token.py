"""processing_jobs.access_token_hash: guests reach their own job with a token (issue #18)

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.add_column(sa.Column("access_token_hash", sa.String(length=64), nullable=True))
    op.create_index(op.f("ix_processing_jobs_access_token_hash"), "processing_jobs", ["access_token_hash"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_processing_jobs_access_token_hash"), table_name="processing_jobs")
    with op.batch_alter_table("processing_jobs") as batch_op:
        batch_op.drop_column("access_token_hash")
