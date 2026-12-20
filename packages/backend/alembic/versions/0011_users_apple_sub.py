"""users.apple_sub for Sign in with Apple (issue #15)

Revision ID: 0011
Revises: 0010
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("apple_sub", sa.String(length=255), nullable=True))
    op.create_index(op.f("ix_users_apple_sub"), "users", ["apple_sub"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_users_apple_sub"), table_name="users")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("apple_sub")
