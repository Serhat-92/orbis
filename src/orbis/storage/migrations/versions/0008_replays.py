"""replay: re-parse stored raw output without touching the target (Faz 7, spec 5.9)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-16 18:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "replays",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("short_id", sa.String(length=16), nullable=False, unique=True),
        sa.Column(
            "scan_id",
            sa.String(length=36),
            sa.ForeignKey("scans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("parser_id", sa.String(length=64), nullable=False),
        sa.Column("previous_parser_id", sa.String(length=64), nullable=True),
        sa.Column("evidence_path", sa.Text(), nullable=False),
        sa.Column("evidence_sha256", sa.String(length=64), nullable=False),
        sa.Column("parse_status", sa.String(length=16), nullable=False),
        sa.Column("observations", sa.Integer(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("replay_id", sa.String(length=36), nullable=True))
        batch_op.create_index("ix_obs_replay", ["replay_id"])


def downgrade() -> None:
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.drop_index("ix_obs_replay")
        batch_op.drop_column("replay_id")
    op.drop_table("replays")
