"""Eski sürümlerle oluşturulmuş workspace'ler güncel kodda açılır, göç eder ve sorgulanır.

``workspaces/<sürüm>/``: o sürümün koduyla ``workspaces/generate.sh`` ile üretilmiş, dondurulmuş
küçük workspace'ler (ağ yok, belgeleme ağı 192.0.2.0/24, kişisel veri ve yerel yol yok). Testler
kopyası üzerinde çalışır; dondurulmuş dosyalar değişmez.

Dondurulmuş workspace'ler: ``v0.6.0`` (şema 7) ve ``schema8-replay`` (main c71e77e, şema 8; bir
replay içerir). İkisi de bugünkü şemaya (10: dal 5'in ``correlation_suggestions`` tablosu ve dal 6'nın
dizinleri) yedek alınarak göç eder.

İki durum:
- **olduğu gibi:** güncel kod workspace'i açar, göç eder (yedekle); veri ve replay'ler korunur;
- **ek göçle:** bugünkü şemanın üstüne bir göç daha eklenir: göç öncesi yedeğin ve verinin
  korunmasının kanıtı.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from orbis.core.application import Application
from orbis.storage import database as dbmod
from orbis.storage.database import MIGRATIONS_DIR

HERE = Path(__file__).parent
WORKSPACES = sorted(p for p in (HERE / "workspaces").iterdir() if p.is_dir())
SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
NAME = "compat"

EXTRA_MIGRATION = """
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0999"
down_revision = "{head}"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("scans") as b:
        b.add_column(sa.Column("compat_note", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("scans") as b:
        b.drop_column("compat_note")
"""


def _counts(db: Path) -> dict[str, int]:
    with closing(sqlite3.connect(db)) as c:
        tables = [
            r[0]
            for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
            if r[0] != "alembic_version"
        ]
        return {t: c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}  # noqa: S608


def _revision(db: Path) -> str:
    with closing(sqlite3.connect(db)) as c:
        return str(c.execute("SELECT version_num FROM alembic_version").fetchone()[0])


@pytest.fixture(params=WORKSPACES, ids=[p.name for p in WORKSPACES])
def workspace(request: pytest.FixtureRequest, isolated_home: Path) -> Iterator[Path]:
    frozen: Path = request.param
    digest = hashlib.sha256((frozen / "project.db").read_bytes()).hexdigest()
    dest = isolated_home / "data" / "workspaces" / NAME
    shutil.copytree(frozen, dest)
    yield dest
    # dondurulmuş dosya hiç değişmedi (testler kopyada çalışır)
    assert hashlib.sha256((frozen / "project.db").read_bytes()).hexdigest() == digest


def _exercise(app: Application) -> None:
    """Envanter, bulgu, geçmiş, workflow ve rapor sorguları; JSON rapor şemaya uyar."""
    hosts = {h.ip for h in app.inventory.hosts()}
    assert {"192.0.2.10", "192.0.2.11"} <= hosts
    assert len(app.inventory.services()) >= 3 and app.inventory.endpoints()
    findings = {f.short_id: f.status for f in app.findings.query(None, None)}
    assert findings["F-0002"] == "false_positive" and len(findings) >= 3
    history = app.inventory.history(100)
    assert {s.origin for s in history} == {"platform", "import"}
    assert [r.short_id for r in app.workflow_runs.list()] == ["R-0001"]
    result = app.reports.generate("json", "compat")
    report = json.loads(result.path.read_text(encoding="utf-8"))
    schema = json.loads((SCHEMAS / "report-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(report)
    assert report["summary"]["hosts"] >= 2 and report["findings"]
    # Şema 9: korelasyon önerileri eski veriden hesaplanabilir; eski ham çıktı Seviye 3 işareti
    # taşımadığı için öneri yoktur (öneriler yalnızca yeniden taranmış kayıtlar içindir).
    assert app.correlation_suggestions.list() == []


def test_opens_and_queries_as_is(workspace: Path) -> None:
    before = _revision(workspace / "project.db")
    replays_before = _counts(workspace / "project.db").get("replays")
    app = Application(workspace=NAME)
    try:
        _exercise(app)
        head = app.db.head_revision()
        if replays_before:  # replay'li workspace: replay ve diff'i göçten sonra da çalışır
            (rp,) = app.replays.list("0001")
            assert rp.short_id == "P-0001" and rp.state == "ready"
            d = app.replays.diff("0001", "P-0001")
            assert (d.added, d.removed, d.changed) == ([], [], [])
    finally:
        app.close()
    assert _revision(workspace / "project.db") == head
    backups = list(workspace.glob("project.db.bak-*"))
    if before == head:
        assert backups == []  # göç gerekmedi, yedek de yok
    else:
        assert len(backups) == 1 and _revision(backups[0]) == before


def test_migrates_with_backup_and_keeps_data(
    workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = workspace / "project.db"
    before, counts = _revision(db), _counts(db)
    mig = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, mig)
    head = dbmod.Database(tmp_path / "probe.db").head_revision()
    (mig / "versions" / "0999_compat.py").write_text(EXTRA_MIGRATION.format(head=head))
    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", mig)

    app = Application(workspace=NAME)
    try:
        assert app.db.current_revision() == "0999"
        _exercise(app)
    finally:
        app.close()

    backups = sorted(workspace.glob("project.db.bak-*"))
    assert len(backups) == 1, backups
    # yedek, göç öncesi workspace'in aynısı: revizyon ve her tablonun satır sayısı
    assert _revision(backups[0]) == before
    assert _counts(backups[0]) == counts
    with closing(sqlite3.connect(db)) as c:
        assert "compat_note" in [r[1] for r in c.execute("PRAGMA table_info(scans)")]
    after = _counts(db)
    assert {t: after[t] for t in counts if t != "reports"} == {
        t: n for t, n in counts.items() if t != "reports"
    }
