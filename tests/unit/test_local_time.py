"""CLI ve TUI aynı yerel saati gösterir; ``--json`` UTC kalır (B-08)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import update
from typer.testing import CliRunner

from orbis.adapters.base import ScanRequest
from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.localtime import when
from orbis.scope.rules import RuleAction
from orbis.storage.tables import Finding, FindingStatusChange, Host, Scan, Service
from tests.unit.test_findings import ep, seed

UTC_TIME = datetime(2026, 12, 31, 23, 19, 5, tzinfo=UTC)
LOCAL = "2027-01-01 02:19"  # Europe/Istanbul: +03, gün de yıl da değişir


@pytest.fixture
def istanbul(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TZ", "Europe/Istanbul")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_when(istanbul: None) -> None:
    assert when(UTC_TIME) == LOCAL
    assert when(UTC_TIME.replace(tzinfo=None)) == LOCAL  # SQLite'tan gelen değer
    assert when(None) == "—"


async def test_cli_shows_local_time(
    app: Application,
    fake_nmap_path: Path,
    istanbul: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COLUMNS", "200")
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    prepared = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    await app.scans.execute(prepared, approved_via="--yes")
    seed(app, ep("s1", "ffuf_json@1", "/admin", 403))
    [finding, *_] = app.findings.query()
    app.findings.set_status(finding.short_id, "confirmed")
    with app.db.session() as s:
        s.execute(update(Scan).values(created_at=UTC_TIME))
        for table in (Host, Service, Finding):
            s.execute(update(table).values(first_seen=UTC_TIME, last_seen=UTC_TIME))
        s.execute(update(FindingStatusChange).values(created_at=UTC_TIME))
        s.commit()
    monkeypatch.setattr(STATE, "_app", app)

    def run(*args: str) -> str:
        # Komutlar kendi döngüsünü kurmaz; aynı süreçte çağrılabilir.
        r = CliRunner().invoke(cli, list(args))
        assert r.exit_code == 0, r.output
        return r.output

    for args in (
        ("history",),
        ("assets", "list"),
        ("assets", "list", "--type", "service"),
        ("assets", "show", "192.0.2.10"),
        ("findings", "list"),
        ("findings", "show", finding.short_id),
    ):
        out = run(*args)
        assert LOCAL in out, (args, out)
        assert "23:19" not in out, (args, out)
    row = json.loads(run("--json", "history"))[-1]
    assert row["created_at"] == "2026-12-31T23:19:05Z"
