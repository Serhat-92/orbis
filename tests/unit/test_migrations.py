from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import text

from orbis.core.exceptions import SchemaVersionError
from orbis.storage import database as dbmod
from orbis.storage.database import MIGRATIONS_DIR, Database
from orbis.storage.tables import Scan


def test_fresh_database_reaches_head(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    assert db.initialize() is None
    assert db.current_revision() == db.head_revision() == "0010"
    assert db.schema_version() == 10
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
    """Alembic öncesi (v0.1.0.dev) workspace: 0001 şeması var, alembic_version yok."""
    from alembic import command

    db = Database(tmp_path / "project.db")
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0001"))
    with db.engine.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))
    assert db.current_revision() is None
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0001-")
    assert db.current_revision() == db.head_revision()
    db.dispose()


def test_unknown_revision_refused(tmp_path: Path) -> None:
    db = Database(tmp_path / "project.db")
    db.initialize()
    with db.engine.begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    with pytest.raises(SchemaVersionError):
        db.initialize()
    db.dispose()


MIGRATION_EXTRA = """
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0099"
down_revision = "0010"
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
    (mig / "versions" / "0099_add_note.py").write_text(MIGRATION_EXTRA)
    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", mig)

    db2 = Database(path)
    backup = db2.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0010-")
    assert db2.current_revision() == "0099"
    db2.dispose()

    with closing(sqlite3.connect(path)) as c:
        cols = [r[1] for r in c.execute("PRAGMA table_info(scans)")]
        assert "note" in cols
        assert c.execute("SELECT short_id FROM scans").fetchall() == [("0001",)]
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone() == ("0010",)
        assert "note" not in [r[1] for r in c.execute("PRAGMA table_info(scans)")]


def test_upgrade_from_0002_keeps_data_and_backs_up(tmp_path: Path) -> None:
    """v0.2.0 workspace'i (şema 0002) Faz 3 şemasına yedek alınarak yükseltilir."""
    from alembic import command

    path = tmp_path / "project.db"
    db = Database(path)
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0002"))
    with db.engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO hosts (id, ip, ip_version, state, hostnames, scope_status, "
                "first_seen, last_seen, labels) VALUES ('h1', '192.0.2.10', 4, 'up', '[]', "
                "'in_scope', '2026-01-01', '2026-01-01', '[]')"
            )
        )
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0002-")
    assert db.current_revision() == db.head_revision()
    with db.engine.connect() as c:
        assert c.execute(text("SELECT ip FROM hosts")).scalar() == "192.0.2.10"
        assert c.execute(text("SELECT count(*) FROM hostnames")).scalar() == 0
    db.dispose()


def test_upgrade_from_0003_keeps_services(tmp_path: Path) -> None:
    """Servis kaydı olan bir workspace: yeni NOT NULL 'conflicts' sütunu varsayılanla dolar."""
    from alembic import command

    db = Database(tmp_path / "project.db")
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0003"))
    with db.engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO hosts (id, ip, ip_version, state, hostnames, scope_status, "
                "first_seen, last_seen, labels) VALUES ('h1', '192.0.2.10', 4, 'up', '[]', "
                "'in_scope', '2026-01-01', '2026-01-01', '[]')"
            )
        )
        c.execute(
            text(
                "INSERT INTO services (id, host_id, transport, port, state, name, first_seen, "
                "last_seen) VALUES ('s1', 'h1', 'tcp', 80, 'open', 'http', '2026-01-01', '2026-01-01')"
            )
        )
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0003-")
    with db.engine.connect() as c:
        assert c.execute(text("SELECT conflicts FROM services")).scalar() == "[]"
    db.dispose()


def test_upgrade_from_0004_adds_findings(tmp_path: Path) -> None:
    from alembic import command

    db = Database(tmp_path / "project.db")
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0004"))
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0004-")
    with db.engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM findings")).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM finding_status_changes")).scalar() == 0
    db.dispose()


def test_upgrade_from_0005_adds_workflow_tables(tmp_path: Path) -> None:
    from alembic import command

    db = Database(tmp_path / "project.db")
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0005"))
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0005-")
    with db.engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM workflow_runs")).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM workflow_tasks")).scalar() == 0
    db.dispose()


def test_upgrade_from_0006_keeps_workflow_tasks(tmp_path: Path) -> None:
    from alembic import command

    db = Database(tmp_path / "project.db")
    db._run(db._alembic_config(), lambda c: command.upgrade(c, "0006"))
    with db.engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO workflow_runs (id, short_id, workflow_id, workflow_version, "
                "workflow_sha256, source_path, inputs, status, reason, created_at, updated_at) "
                "VALUES ('r1', 'R-0001', 'w', 1, 'x', 'w.yaml', '{}', 'PENDING', '', "
                "'2026-01-01', '2026-01-01')"
            )
        )
        c.execute(
            text(
                "INSERT INTO workflow_tasks (id, run_id, step_id, item_key, status, attempts, "
                "reason, created_at, updated_at) VALUES ('t1', 'r1', 'a', '', 'PENDING', 0, '', "
                "'2026-01-01', '2026-01-01')"
            )
        )
    backup = db.initialize()
    assert backup is not None and backup.name.startswith("project.db.bak-0006-")
    with db.engine.connect() as c:
        row = c.execute(text("SELECT step_id, item, pgid FROM workflow_tasks")).one()
        assert tuple(row) == ("a", None, None)
    db.dispose()


def _schema(path: Path) -> dict[str, object]:
    """Her tablonun yapısı: sütunlar, dizinler (sütunlarıyla) ve yabancı anahtarlar.

    CREATE metni karşılaştırılmaz: önceki göçlerin toplu tablo yeniden kurulumu kısıtların sırasını
    çalıştırmadan çalıştırmaya değiştirebilir (anlam aynı)."""
    with closing(sqlite3.connect(path)) as c:
        out: dict[str, object] = {}
        tables = [
            r[0]
            for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if r[0] != "alembic_version" and not r[0].startswith("sqlite_")
        ]
        for t in tables:
            cols = sorted(c.execute(f'PRAGMA table_info("{t}")').fetchall())
            idx = sorted(
                (
                    unique,
                    tuple(r[2] for r in c.execute(f'PRAGMA index_info("{name}")')),
                )
                for _seq, name, unique, *_ in c.execute(f'PRAGMA index_list("{t}")')
            )
            fks = sorted(r[2:] for r in c.execute(f'PRAGMA foreign_key_list("{t}")'))
            out[t] = (cols, idx, fks)
        return out


def test_0009_only_adds_a_new_table(tmp_path: Path) -> None:
    """Şema 9 (korelasyon önerileri): yalnızca yeni tablo; mevcut tablolar ve dizinler aynı."""
    from alembic import command

    old, new = tmp_path / "old.db", tmp_path / "new.db"
    a = Database(old)
    a._run(a._alembic_config(), lambda c: command.upgrade(c, "0008"))
    a.dispose()
    b = Database(new)
    b._run(b._alembic_config(), lambda c: command.upgrade(c, "0008"))
    b._run(b._alembic_config(), lambda c: command.upgrade(c, "0009"))
    b.dispose()
    before, after = _schema(old), _schema(new)
    assert {k: after[k] for k in before} == before  # mevcut her tablo/dizin birebir aynı
    assert set(after) - set(before) == {"correlation_suggestions"}

    # Geri göç yalnızca yeni tabloyu kaldırır
    b = Database(new)
    b._run(b._alembic_config(), lambda c: command.downgrade(c, "0008"))
    b.dispose()
    assert _schema(new) == before


def test_0010_only_adds_indexes(tmp_path: Path) -> None:
    """Şema 10 (büyük workspace dizinleri): yalnızca yeni dizinler; tablo ve sütunlar aynı."""
    from alembic import command

    old, new = tmp_path / "old.db", tmp_path / "new.db"
    for path, rev in ((old, "0009"), (new, "0010")):
        db = Database(path)
        db._run(db._alembic_config(), lambda c, rev=rev: command.upgrade(c, rev))
        db.dispose()
    before, after = _schema(old), _schema(new)
    assert set(before) == set(after)  # tablo eklenmedi/silinmedi
    added: dict[str, set[object]] = {}
    for table in before:
        cols_b, idx_b, fks_b = before[table]  # type: ignore[misc]
        cols_a, idx_a, fks_a = after[table]  # type: ignore[misc]
        assert (cols_a, fks_a) == (cols_b, fks_b), table  # sütunlar ve FK aynı
        assert set(idx_b) <= set(idx_a), table  # var olan dizin kalktı/değişmedi
        if set(idx_a) - set(idx_b):
            added[table] = set(idx_a) - set(idx_b)
    assert added == {
        "observations": {(0, ("scan_id", "replay_id"))},
        "entity_observations": {(0, ("observation_id",))},
        "coverage": {(0, ("scan_id",))},
        "evidence": {(0, ("scan_id",))},
    }
    db = Database(new)
    db._run(db._alembic_config(), lambda c: command.downgrade(c, "0009"))
    db.dispose()
    assert _schema(new) == before
