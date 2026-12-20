"""TUI eylemleri (Faz 5, faz-5/tui-actions).

- **DoD 1 + DoD 4:** uçtan uca senaryo yalnızca klavye girdisiyle (Pilot ``press``; fare olayı
  yok, hiçbir terminal komutu yok): workspace oluştur → kapsam ekle → tarama önizle/onayla →
  öneriyi çalıştır → bulguyu işaretle → rapor üret.
- İptal sonrası alt süreç kalmaz; MÜDAHALECİ güçlü onay; sudo TUI'de engellenir; workflow
  onayı/reddi/sürdürme/iptal; aday ve çelişki kararları; R8 (TUI okurken arka planda workflow).
"""

from __future__ import annotations

import asyncio
import os
import threading
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from textual import events
from textual.widgets import DataTable

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ScanState, TestType
from orbis.scope.rules import RuleAction
from orbis.tui.actions.misc import (
    CandidateScreen,
    ConfirmScreen,
    FindingStatusScreen,
    NewReportScreen,
    NewRuleScreen,
    NewWorkspaceScreen,
    ResolveScreen,
)
from orbis.tui.actions.scan import NewScanScreen, PreviewScreen, ScanRunScreen
from orbis.tui.actions.workflow import (
    ApprovalScreen,
    RunActionsScreen,
    StartWorkflowScreen,
    WorkflowRunScreen,
)
from orbis.tui.app import OrbisApp
from tests.tui_support import focus, settle, wait_until

SIZE = (130, 45)


class KeyboardOnly(OrbisApp):
    """Fare olaylarını sayar: DoD 4 senaryosunda hiç olmamalı."""

    mouse_events = 0

    def on_event(self, event: events.Event) -> Any:
        if isinstance(event, events.MouseEvent):
            type(self).mouse_events += 1
        return super().on_event(event)


async def wait_for(pilot: Any, tui: OrbisApp, cond: Any, timeout: float = 30) -> None:
    await wait_until(tui, pilot, cond, "koşul", timeout)


async def type_text(pilot: Any, text: str) -> None:
    await pilot.press(*["space" if c == " " else c for c in text])


@pytest.fixture
def env(fake_web_tools: Path, wordlist: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ORBIS_WORDLISTS_WEB_STANDARD", str(wordlist))
    return fake_web_tools


# ------------------------------------------------------------------ DoD 1 + DoD 4
async def test_dod_end_to_end_keyboard_only(app: Application, env: Path) -> None:
    KeyboardOnly.mouse_events = 0
    tui = KeyboardOnly(app)
    async with tui.run_test(size=SIZE) as pilot:
        await settle(tui, pilot)

        # 1) workspace oluştur (beyan işaretlenmeden oluşturulamaz)
        await pilot.press("g")
        await settle(tui, pilot)
        await pilot.press("n")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, NewWorkspaceScreen), "yeni workspace"
        )
        await type_text(pilot, "dod-lab")
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert isinstance(tui.screen, NewWorkspaceScreen)  # beyan yok: reddedildi
        await pilot.press("tab", "tab", "space", "ctrl+s")
        await settle(tui, pilot)
        assert tui.bridge.application.layout.name == "dod-lab"
        lab = tui.bridge.application

        # 2) kapsam ekle
        await pilot.press("p")
        await settle(tui, pilot)
        await pilot.press("n")
        await wait_until(tui, pilot, lambda: isinstance(tui.screen, NewRuleScreen), "NewRuleScreen")
        await type_text(pilot, "192.0.2.0/24")
        await pilot.press("enter")
        await settle(tui, pilot)
        assert [r.value for r in lab.scope.load().rules] == ["192.0.2.0/24"]

        # 3) tarama önizle → onayla → canlı çalıştır
        await pilot.press("s")
        await settle(tui, pilot)
        await pilot.press("n")
        await wait_until(tui, pilot, lambda: isinstance(tui.screen, NewScanScreen), "NewScanScreen")
        await type_text(pilot, "192.0.2.10")
        await pilot.press("ctrl+s")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        shown = str(tui.screen.query_one("#preview").render())
        assert "nmap" in shown and "<workspace>/scans/" in shown
        assert str(tui.bridge.application.layout.root) not in shown  # yerel yol sızmaz
        await pilot.press("y")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, ScanRunScreen))
        run = tui.screen
        assert isinstance(run, ScanRunScreen)
        await wait_for(pilot, tui, lambda: run.finished)
        assert run.outcome is not None and run.outcome.state is ScanState.COMPLETED
        await pilot.press("enter")
        await settle(tui, pilot)

        # 4) öneriyi çalıştır (Dashboard, Enter)
        await pilot.press("d")
        await wait_for(pilot, tui, lambda: tui.pane("dashboard").suggestion_rows, timeout=60)  # type: ignore[attr-defined]
        await pilot.press("enter")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        await pilot.press("y")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, ScanRunScreen))
        run = tui.screen
        assert isinstance(run, ScanRunScreen)
        await wait_for(pilot, tui, lambda: run.finished)
        await pilot.press("enter")
        await settle(tui, pilot)
        assert len(lab.inventory.history()) == 2

        # 5) bulguyu işaretle
        findings = lab.findings.query()
        assert findings, "öneri taramasından bulgu çıkmalı"
        await pilot.press("f")
        await settle(tui, pilot)
        await pilot.press("enter")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, FindingStatusScreen), "FindingStatusScreen"
        )
        await pilot.press("enter", "down", "enter", "ctrl+s")  # open → confirmed
        await settle(tui, pilot)
        first = sorted(lab.findings.query(), key=lambda f: f.short_id)
        assert any(f.status == "confirmed" for f in first)

        # 6) rapor üret
        await pilot.press("r")
        await settle(tui, pilot)
        await pilot.press("n")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, NewReportScreen), "NewReportScreen"
        )
        await pilot.press("ctrl+s")
        await settle(tui, pilot)
        reports = list(lab.layout.reports_dir.glob("*.html"))
        assert len(reports) == 1
        assert "confirmed" in reports[0].read_text()
    assert KeyboardOnly.mouse_events == 0  # DoD 4: yalnızca klavye
    events_log = lab.audit.path.read_text()
    for event in ("scope.rule_added", '"approval"', "finding.status", "report.generated"):
        assert event in events_log, event


# ------------------------------------------------------------------ tarama ayrıntıları
@pytest.fixture
def lab(app: Application, env: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    return app


async def test_decline_records_and_runs_nothing(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["192.0.2.10"]))
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        await pilot.press("n")
        await settle(tui, pilot)
    (scan,) = lab.inventory.history()
    assert scan.state == ScanState.DECLINED.value
    assert not (lab.layout.scan_dir(scan.short_id) / "raw.xml").exists()


async def test_out_of_scope_preview_cannot_be_approved(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["203.0.113.5"]))
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        assert "✖" in str(tui.screen.query_one("#preview").render())
        await pilot.press("y")  # etkisiz
        await pilot.pause()
        assert isinstance(tui.screen, PreviewScreen)
        await pilot.press("escape")
        await settle(tui, pilot)
    assert lab.inventory.history()[0].state == ScanState.REJECTED.value


async def test_intrusive_requires_typed_strong_confirmation(
    lab: Application, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def prepare() -> Any:
        return await lab.scans.prepare(
            "nmap",
            ScanRequest(targets=("192.0.2.10",), raw_args=("--script", "default")),
        )

    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(prepare)
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        preview = tui.screen
        assert isinstance(preview, PreviewScreen) and preview.prepared.needs_strong_confirmation
        await pilot.press("y")  # basit onay MÜDAHALECİ'de işe yaramaz
        await pilot.pause()
        assert tui.screen is preview
        await type_text(pilot, "yanlış")
        await pilot.press("enter")
        await pilot.pause()
        assert tui.screen is preview
        preview.query_one("#strong").value = ""  # type: ignore[attr-defined]
        await type_text(pilot, "evet, müdahaleci")
        await pilot.press("enter")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, ScanRunScreen))
        run = tui.screen
        await wait_for(pilot, tui, lambda: run.finished)  # type: ignore[attr-defined]
    audit = lab.audit.path.read_text()
    assert '"via": "interactive-strong"' in audit


async def test_sudo_is_never_requested_from_tui(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(
            lambda: lab.scans.prepare(
                "nmap", ScanRequest(targets=("192.0.2.10",), raw_args=("-sS",))
            )
        )
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        text = str(tui.screen.query_one("#preview").render())
        assert "orbis scan … --sudo" in text
        assert not tui.screen.prepared.elevated  # type: ignore[attr-defined]
        await pilot.press("y")
        await pilot.pause()
        assert isinstance(tui.screen, PreviewScreen)  # reddedilen önizleme onaylanamaz


async def test_cancel_kills_process_group_and_records(
    lab: Application, env: Path, tmp_path: Path
) -> None:
    child_file = tmp_path / "child.pid"
    (env / "nmap-sleep").write_text("60")
    (env / "nmap-fork").write_text(str(child_file))
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["192.0.2.10"]))
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        await pilot.press("y")
        await wait_for(pilot, tui, child_file.exists)
        run = tui.screen
        assert isinstance(run, ScanRunScreen)
        await pilot.press("escape")  # sürerken kapatılamaz
        assert tui.screen is run
        await pilot.press("c")
        await wait_for(pilot, tui, lambda: run.finished)
        assert run.cancelled
        await pilot.press("enter")
        await pilot.pause()
    child = int(child_file.read_text())
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        pytest.fail("alt süreç iptalden sonra hâlâ yaşıyor")
    assert lab.inventory.history()[0].state == ScanState.CANCELLED.value


async def test_live_log_shows_tool_output_as_plain_text(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["192.0.2.10"]))
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        await pilot.press("y")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, ScanRunScreen))
        run = tui.screen
        await wait_for(pilot, tui, lambda: run.finished)  # type: ignore[attr-defined]
        log = run.query_one("#log")
        lines = [line.text for line in log.lines]  # type: ignore[attr-defined]
        assert any("About 50.00% done" in ln for ln in lines)
        bar = run.query_one("#progress")
        assert bar.percentage == 1.0  # type: ignore[attr-defined]


async def test_t9_live_output_is_plain_text(lab: Application) -> None:
    from orbis.core.events import SCAN_OUTPUT_LINE

    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["192.0.2.10"]))
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, PreviewScreen))
        await pilot.press("y")
        await wait_for(pilot, tui, lambda: isinstance(tui.screen, ScanRunScreen))
        run = tui.screen
        assert isinstance(run, ScanRunScreen)
        await wait_for(pilot, tui, lambda: run.finished)
        hostile = "[bold red]x[/bold red]\x1b]52;c;ZXZpbA==\x07\x1b[2Jok"
        log = run.query_one("#log")
        before = len(log.lines)  # type: ignore[attr-defined]
        lab.bus.emit(
            SCAN_OUTPUT_LINE,
            correlation_id=run.prepared.short_id,
            data={"stream": "stdout", "line": hostile},
        )
        await wait_until(tui, pilot, lambda: len(log.lines) > before, "log satırı")  # type: ignore[attr-defined]
        last = log.lines[-1]  # type: ignore[attr-defined]
        assert last.text == "[bold red]x[/bold red]ok"


# ------------------------------------------------------------------ workflow
async def test_workflow_start_approve_from_tui(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        await pilot.press("w")
        await settle(tui, pilot)
        await pilot.press("n")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, StartWorkflowScreen), "workflow formu"
        )
        form = tui.screen
        assert isinstance(form, StartWorkflowScreen)
        form.query_one("#template").value = "web-recon-basic"  # type: ignore[attr-defined]
        await settle(tui, pilot)
        await focus(tui, pilot, form.query_one("#in-target"))
        await type_text(pilot, "192.0.2.10")
        await pilot.press("ctrl+s")
        await wait_for(
            pilot, tui, lambda: isinstance(tui.screen, (WorkflowRunScreen, ApprovalScreen))
        )
        approvals = 0
        while True:
            await wait_for(
                pilot,
                tui,
                lambda: (
                    isinstance(tui.screen, ApprovalScreen)
                    or (isinstance(tui.screen, WorkflowRunScreen) and tui.screen.finished)
                ),
                timeout=60,
            )
            if isinstance(tui.screen, ApprovalScreen):
                approvals += 1
                await pilot.press("t")  # bu adımın tümü
                continue
            break
        screen = tui.screen
        assert isinstance(screen, WorkflowRunScreen)
        assert screen.view is not None and screen.view.status.value == "COMPLETED"
        assert approvals >= 1
        await pilot.press("enter")
        await settle(tui, pilot)
    audit = lab.audit.path.read_text()
    assert "workflow.approved" in audit or '"via": "interactive"' in audit


async def test_paused_run_decline_and_cancel(lab: Application, tmp_path: Path) -> None:
    from orbis.core.services.workflow_executor import SilentUI
    from orbis.workflow.templates import resolve_source

    view = await lab.actions.start_workflow("web-recon-basic", {"target": "192.0.2.10"}, SilentUI())
    assert view.status.value == "PAUSED"
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        await pilot.press("w")
        await settle(tui, pilot)
        table = tui.query_one("#runs", DataTable)
        await focus(tui, pilot, table)
        await pilot.press("enter")
        await wait_until(
            tui,
            pilot,
            lambda: isinstance(tui.screen, RunActionsScreen) and bool(tui.screen.waiting),
            "RunActionsScreen (onay bekliyor)",
        )
        await pilot.press("d")
        await settle(tui, pilot)
    statuses = {t.label: t.status.value for t in lab.workflow_runs.get(view.short_id).tasks}
    assert "DECLINED" in statuses.values()
    assert resolve_source("web-recon-basic").exists()


async def test_workflow_cancel_from_run_screen(lab: Application, env: Path, tmp_path: Path) -> None:
    (env / "nmap-sleep").write_text("60")
    wf = tmp_path / "slow.yaml"
    wf.write_text(
        yaml.safe_dump(
            {
                "id": "slow",
                "name": "slow",
                "version": 1,
                "steps": [{"id": "a", "uses": "nmap", "with": {"targets": "192.0.2.10"}}],
            }
        )
    )
    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        tui.push_screen(
            WorkflowRunScreen("slow", lambda ui: lab.actions.start_workflow(str(wf), {}, ui), None)
        )
        await wait_for(
            pilot,
            tui,
            lambda: bool(lab.workflow_runs.list()) and lab.workflow_runs.list()[-1].task("a").pgid,
        )
        await pilot.press("c")
        screen = tui.screen
        await wait_for(pilot, tui, lambda: screen.finished)  # type: ignore[attr-defined]
    run = lab.workflow_runs.list()[-1]
    assert run.status.value == "CANCELLED"


# ------------------------------------------------------------------ kapsam, aday, çelişki
async def test_candidate_accept_and_wide_rule_confirmation(app: Application, env: Path) -> None:
    rule = app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    app.scope.add_rule(rule)
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    await app.scans.execute(p, approved_via="--yes")
    app.scope.remove_rule(rule.id)  # host aday olur
    tui = OrbisApp(app)
    async with tui.run_test(size=SIZE) as pilot:
        await pilot.press("p")
        await settle(tui, pilot)
        await pilot.press("enter")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, CandidateScreen), "CandidateScreen"
        )
        await pilot.press("a")
        await settle(tui, pilot)
        assert any(r.value == "192.0.2.10" for r in app.scope.load().rules)
        # geniş CIDR onay ister
        await pilot.press("n")
        await type_text(pilot, "10.0.0.0/8")
        await pilot.press("enter")
        await wait_until(
            tui, pilot, lambda: isinstance(tui.screen, ConfirmScreen), "geniş CIDR onayı"
        )
        await pilot.press("n")  # hayır
        await settle(tui, pilot)
    assert all(r.value != "10.0.0.0/8" for r in app.scope.load().rules)


async def test_conflict_resolution_from_assets(app: Application) -> None:
    from tests.unit.test_curation import conflict

    conflict(app)
    tui = OrbisApp(app)
    async with tui.run_test(size=SIZE) as pilot:
        await pilot.press("a")
        await settle(tui, pilot)
        tree = tui.query_one("#tree")
        for line in range(tree.last_line + 1):  # type: ignore[attr-defined]
            tree.cursor_line = line  # type: ignore[attr-defined]
            if getattr(tree.cursor_node.data, "conflicts", None):  # type: ignore[attr-defined]
                break
        else:
            pytest.fail("çelişkili servis ağaçta yok")
        assert "⇄" in str(tree.cursor_node.label)  # type: ignore[attr-defined]
        await pilot.press("enter")
        await wait_until(tui, pilot, lambda: isinstance(tui.screen, ResolveScreen), "ResolveScreen")
        await pilot.press("tab")
        await type_text(pilot, "lab")
        await pilot.press("enter")
        await settle(tui, pilot)
    assert "conflict.resolved" in app.audit.path.read_text()


# ------------------------------------------------------------------ R8
async def test_r8_tui_reads_while_workflow_runs_in_background(lab: Application, env: Path) -> None:
    """Arka planda (ayrı Application, ayrı iş parçacığı — ayrı bir süreçteki CLI gibi)
    workflow yazar; TUI ekranları sürekli okur. Kilit hatası veya worker hatası olmamalı."""
    (env / "nmap-sleep").write_text("1")
    other = Application(workspace="lab")
    from orbis.core.services.workflow_executor import SilentUI

    errors: list[BaseException] = []

    def background() -> None:
        try:
            asyncio.run(
                other.actions.start_workflow(
                    "quick-inventory", {"target": "192.0.2.10"}, SilentUI()
                )
            )
        except BaseException as exc:
            errors.append(exc)

    tui = OrbisApp(lab)
    async with tui.run_test(size=SIZE) as pilot:
        worker = threading.Thread(target=background)
        worker.start()
        reads = 0
        while worker.is_alive() or reads < 20:
            for key in ("d", "a", "s", "w", "f"):
                await pilot.press(key)
                await settle(tui, pilot)
                reads += 1
        worker.join(timeout=120)
        await settle(tui, pilot)
    other.close()
    assert not errors, errors
    runs = lab.workflow_runs.list()
    assert runs and runs[-1].status.value in ("COMPLETED", "PAUSED")
    assert reads >= 20
