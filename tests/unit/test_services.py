"""ScanService uçtan uca: sahte nmap ile önizleme → onay → yürütme → ayrıştırma → envanter."""

from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import ExecutionError, ScopeViolationError, WorkspaceExistsError
from orbis.core.models.enums import ParseStatus, ScanState, TestType
from orbis.scope.rules import RuleAction


def add(app: Application, value: str, action: RuleAction = RuleAction.INCLUDE) -> None:
    app.scope.add_rule(app.scope.build_rule(value, action, (TestType.ACTIVE_DISCOVERY,)))


async def test_preview_equals_executed_argv(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    prepared = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",), profile="fast"))
    assert prepared.allowed and prepared.short_id == "0001"
    assert prepared.tool_version == "7.95"
    outcome = await app.scans.execute(prepared, approved_via="--yes")
    assert outcome.state is ScanState.COMPLETED
    assert outcome.parse_status is ParseStatus.OK
    executed = (outcome.workdir / "raw.xml.argv").read_text().split("\x00")
    # argv[0] çözümlenmiş yol olabilir; geri kalanı bayt bayt aynı olmalı
    assert Path(executed[0]).name == "nmap"
    assert tuple(executed[1:]) == prepared.spec.argv[1:]

    hosts = app.inventory.hosts()
    assert [h.ip for h in hosts] == ["192.0.2.10", "192.0.2.11"]
    view = app.inventory.show("192.0.2.10")
    assert [(s.port, s.product) for s in view.services] == [
        (22, "OpenSSH"),
        (80, "Apache httpd"),
        (3306, "MySQL"),
    ]
    src = view.service_sources[view.services[0].id][0]
    assert src.scan_short_id == "0001" and src.evidence_path == "scans/0001/raw.xml"
    assert (outcome.workdir / "command.json").is_file()
    assert "raw.xml" in (outcome.workdir / "checksums.sha256").read_text()

    events = [r["event"] for r in app.audit.read()]
    assert events.count("preview") == 1 and "approval" in events and events[-1] == "scan.finished"


async def test_rescan_updates_not_duplicates(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    for _ in range(2):
        p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
        await app.scans.execute(p, approved_via="--yes")
    view = app.inventory.show("192.0.2.10")
    assert len(view.services) == 3
    assert len(view.service_sources[view.services[0].id]) == 2  # iki gözlem, tek servis
    assert [s.short_id for s in app.inventory.history()] == ["0002", "0001"]


async def test_out_of_scope_is_rejected_and_audited(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    add(app, "192.0.2.10", RuleAction.EXCLUDE)
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    assert not p.allowed and "exclude" in (p.rejection or "")
    with pytest.raises(ScopeViolationError):
        await app.scans.execute(p, approved_via="--yes")
    assert app.inventory.history()[0].state == "REJECTED"
    rec = [r for r in app.audit.read() if r["event"] == "scope.decision"][-1]
    assert rec["allowed"] is False and rec["rules"] == ["r2"]


async def test_dry_run_persists_nothing(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)), dry_run=True)
    assert p.short_id is None and p.allowed
    assert app.inventory.history() == []
    with pytest.raises(ExecutionError):
        await app.scans.execute(p)


async def test_intrusive_cannot_use_yes(app: Application, fake_nmap_path: Path) -> None:
    from tests.conftest import INTRUSIVE_TEST_FLAG, use_intrusive_nmap

    use_intrusive_nmap(app)
    add(app, "192.0.2.0/24")
    p = await app.scans.prepare(
        "nmap",
        ScanRequest(targets=("192.0.2.10",), profile="custom", raw_args=(INTRUSIVE_TEST_FLAG,)),
    )
    assert p.needs_strong_confirmation
    with pytest.raises(ExecutionError):
        await app.scans.execute(p, approved_via="--yes")


async def test_root_params_rejected_when_not_root(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",), raw_args=("-sS",)))
    assert not p.allowed and "root" in (p.rejection or "")


async def test_decline(app: Application, fake_nmap_path: Path) -> None:
    add(app, "192.0.2.0/24")
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    app.scans.decline(p)
    assert app.inventory.history()[0].state == "DECLINED"


def test_workspace_lifecycle(app: Application) -> None:
    assert app.workspaces.list() == ["lab"]
    with pytest.raises(WorkspaceExistsError):
        app.workspaces.init("lab")
    app.workspaces.init("second")
    assert app.workspaces.active().name == "second"
    assert app.db.schema_version() == 10
