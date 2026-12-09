"""workflow task data for the executor

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10 10:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("workflow_tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("item", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("output", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("preview", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("approved_via", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("pgid", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("workflow_tasks", schema=None) as batch_op:
        batch_op.drop_column("pgid")
        batch_op.drop_column("approved_via")
        batch_op.drop_column("preview")
        batch_op.drop_column("output")
        batch_op.drop_column("item")
