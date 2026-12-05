from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import text

from aracim.core.exceptions import SchemaVersionError
from aracim.storage import database as dbmod
from aracim.storage.database import MIGRATIONS_DIR, Database
from aracim.storage.tables import Base, Scan


def test_fresh_database_reaches_head(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    assert db.initialize() is None
    assert db.current_revision() == db.head_revision() == "0001"
    assert db.schema_version() == 1
    with db.engine.connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1
    db.dispose()


def test_initialize_is_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    db.initialize()
    assert db.initialize() is None
    assert list(tmp_path.glob("*.bak-*")) == []
    db.dispose()


def test_legacy_create_all_database_is_stamped(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    Base.metadata.create_all(db.engine)  # Alembic öncesi workspace
    assert db.current_revision() is None
    assert db.initialize() is None
    assert db.current_revision() == "0001"
    db.dispose()


def test_unknown_revision_refused(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    db.initialize()
    with db.engine.begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    with pytest.raises(SchemaVersionError):
        db.initialize()
    db.dispose()


MIGRATION_0002 = """
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("scans") as b:
        b.add_column(sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("scans") as b:
        b.drop_column("note")
"""


def test_upgrade_takes_backup_and_keeps_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "project.db"
    db = Database(path)
    db.initialize()
    db.write(
        lambda s: s.add(
            Scan(
                short_id="0001",
                tool_id="nmap",
                adapter_version="1",
                tool_version=None,
                profile="fast",
                argv=[],
                targets=[],
                test_type="",
                risk="",
                state="COMPLETED",
            )
        )
    )
    db.dispose()

    mig = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, mig)
    (mig / "versions" / "0002_add_note.py").write_text(MIGRATION_0002)
    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", mig)

    db2 = Database(path)
    backup = db2.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0001-")
    assert db2.current_revision() == "0002"
    db2.dispose()

    with closing(sqlite3.connect(path)) as c:
        cols = [r[1] for r in c.execute("PRAGMA table_info(scans)")]
        assert "note" in cols
        assert c.execute("SELECT short_id FROM scans").fetchall() == [("0001",)]
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone() == ("0001",)
        assert "note" not in [r[1] for r in c.execute("PRAGMA table_info(scans)")]
