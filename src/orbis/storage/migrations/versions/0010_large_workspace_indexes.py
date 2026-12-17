"""indexes for large workspaces (Faz 7 dal 6)

Only new indexes: no table, column or existing index changes. Chosen with EXPLAIN QUERY PLAN on
a synthetic 267k-observation workspace (docs/performance.md):

- ix_obs_scan (observations.scan_id, replay_id): diff snapshots, scan views
- ix_eo_observation (entity_observations.observation_id): incremental derivation, rebuild
- ix_coverage_scan, ix_evidence_scan (scan_id): per-scan coverage and evidence

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-18 09:00:00
"""

from __future__ import annotations

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_obs_scan", "observations", ["scan_id", "replay_id"]),
    ("ix_eo_observation", "entity_observations", ["observation_id"]),
    ("ix_coverage_scan", "coverage", ["scan_id"]),
    ("ix_evidence_scan", "evidence", ["scan_id"]),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
