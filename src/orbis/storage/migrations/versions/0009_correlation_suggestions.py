"""correlation level 3 suggestions and the user's decision (Faz 7 dal 5, spec 8.2)

Only a new table: no existing table or column changes.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-17 09:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "correlation_suggestions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("short_id", sa.String(length=16), nullable=False, unique=True),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("a_id", sa.String(length=36), nullable=False),
        sa.Column("b_id", sa.String(length=36), nullable=False),
        sa.Column("a_value", sa.String(length=512), nullable=False),
        sa.Column("b_value", sa.String(length=512), nullable=False),
        sa.Column("signals", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("canonical_id", sa.String(length=36), nullable=True),
        sa.Column("actor", sa.String(length=128), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("entity_type", "a_id", "b_id"),
    )


def downgrade() -> None:
    op.drop_table("correlation_suggestions")
