"""TUI iskeleti (Faz 5, faz-5/tui-core): mimari sınır, klavye gezintisi, yardım ekranı,
olay köprüsü ve T9 (dış veri düz metin)."""

from __future__ import annotations

import ast
import asyncio
import threading
from pathlib import Path

import pytest
from textual.widgets import RichLog, Static, TabbedContent

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.events import SCAN_STATE_CHANGED, SCOPE_CANDIDATE_FOUND, Event
from orbis.core.exceptions import NoActiveWorkspaceError
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction
from orbis.tui.app import TABS, OrbisApp
from orbis.tui.help import HelpScreen
from orbis.tui.text import plain
from orbis.tui.widgets import StatusBar, TopBar, describe
from tests.tui_support import settle

TUI = Path(__file__).parents[2] / "src" / "orbis" / "tui"
BANNED = (
    "orbis.storage",
    "orbis.execution",
    "orbis.adapters",
    "orbis.parsers",
    "sqlalchemy",
    "subprocess",
)


def test_tui_package_only_uses_core_services() -> None:
    """Kabul kriteri: TUI depolama/yürütme/adaptör/parser katmanlarına doğrudan erişemez."""
    seen: list[str] = []
    for path in sorted(TUI.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                seen.append(name)
                assert not name.startswith(BANNED), f"{path.name}: {name}"
    assert "orbis.core.application" in seen and "orbis.core.events" in seen


@pytest.fixture
async def lab(app: Application, fake_nmap_path: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    await app.scans.execute(p, approved_via="--yes")
    return app


def summary_text(tui: OrbisApp) -> str:
    return str(getattr(tui.query_one("#summary", Static).render(), "plain", ""))


def status_text(tui: OrbisApp) -> str:
    return tui.query_one(StatusBar).message.plain


async def test_keyboard_navigation_help_and_theme(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=(120, 40)) as pilot:
        await tui.workers.wait_for_complete()
        await settle(tui, pilot)
        tabs = tui.query_one(TabbedContent)
        assert tabs.active == "dashboard"
        for tab, key, _label, _pane in TABS:
            await pilot.press(key)
            assert tabs.active == tab
        await pilot.press("d")
        assert tabs.active == "dashboard"

        await pilot.press("question_mark")
        assert isinstance(tui.screen, HelpScreen)
        listed = tui.screen.shortcuts
        assert listed == tui.shortcuts()
        keys = {k for k, _ in listed}
        assert {"d", "a", "s", "w", "f", "r", "p", "g", "?", "t", "q", "ctrl+r"} <= keys
        assert all(desc for _, desc in listed)
        await pilot.press("escape")
        assert not isinstance(tui.screen, HelpScreen)

        theme = tui.theme
        await pilot.press("t")
        assert tui.theme != theme
        await pilot.press("t")
        assert tui.theme == theme

        bar = tui.query_one(TopBar)
        assert bar.workspace == "lab" and bar.mode == "beginner"
        summary = summary_text(tui)
        assert "Host: 2" in summary and "Tarama: 1" in summary
        await pilot.press("q")
    assert tui.return_code == 0


async def test_events_from_another_thread_reach_the_ui(lab: Application) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=(120, 40)) as pilot:
        await tui.workers.wait_for_complete()

        def worker() -> None:
            lab.bus.emit(SCAN_STATE_CHANGED, correlation_id="0042", data={"to": "RUNNING"})

        t = threading.Thread(target=worker)
        t.start()
        t.join()
        await settle(tui, pilot)
        assert status_text(tui) == "Tarama 0042: RUNNING"
        log = tui.query_one("#events", RichLog)
        assert any("Tarama 0042: RUNNING" in line.text for line in log.lines)
        n = len(log.lines)
        for done in (1, 2, 3):
            lab.bus.emit("scan.progress", correlation_id="0042", data={"done": done, "total": 9})
        await settle(tui, pilot)
        assert status_text(tui) == "Tarama 0042: 3/9" and len(log.lines) == n


async def test_real_scan_events_update_status_and_summary(
    lab: Application, fake_nmap_path: Path
) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=(120, 40)) as pilot:
        await tui.workers.wait_for_complete()
        p = await lab.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
        await lab.scans.execute(p, approved_via="--yes")
        await settle(tui, pilot)
        await tui.workers.wait_for_complete()
        await settle(tui, pilot)
        log = tui.query_one("#events", RichLog)
        lines = [line.text for line in log.lines]
        assert any("Onay bekliyor: 0002" in ln for ln in lines)
        assert any("Tarama 0002: COMPLETED" in ln for ln in lines)
        assert "Tarama: 2" in summary_text(tui)


async def test_t9_target_text_is_shown_as_plain_text(lab: Application) -> None:
    hostile = "[bold red]evil[/bold red]\x1b[2J\x1b]0;title\x07\r\nx"
    tui = OrbisApp(lab)
    async with tui.run_test(size=(120, 40)) as pilot:
        await tui.workers.wait_for_complete()
        lab.bus.emit(SCOPE_CANDIDATE_FOUND, data={"value": hostile, "kind": "hostname"})
        await settle(tui, pilot)
        shown = status_text(tui)
        assert "[bold red]evil[/bold red]" in shown  # markup yorumlanmadı
        assert "\x1b" not in shown and "\x07" not in shown and "\n" not in shown
        assert not tui.query_one(StatusBar).message.spans  # stil enjekte edilmedi


def test_plain_and_describe() -> None:
    t = plain("[b]x[/b]\x1b[31m")
    assert t.plain == "[b]x[/b]" and not t.spans
    assert describe(Event(type="unknown.event")) is None
    ev = Event(type="scan.progress", correlation_id="0001", data={"done": 3, "total": 9})
    text = describe(ev)
    assert text is not None and text.plain == "Tarama 0001: 3/9"


def test_no_color_is_respected(lab: Application, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    assert OrbisApp(lab).no_color
    monkeypatch.delenv("NO_COLOR")
    assert not OrbisApp(lab).no_color


def test_tui_command_requires_workspace(isolated_home: Path) -> None:
    from orbis.cli.commands.tui import tui_command
    from orbis.cli.state import STATE

    STATE._app = None
    STATE.workspace = None
    try:
        with pytest.raises(NoActiveWorkspaceError):
            tui_command()
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None


def test_status_text_follows_ui_language() -> None:
    from orbis import i18n

    ev = Event(type="scope.candidate_found", data={"value": "app.lab.local"})
    try:
        i18n.set_language("en")
        text = describe(ev)
        assert text is not None and text.plain == "⚠ Scope candidate: app.lab.local"
    finally:
        i18n.set_language("tr")
    text = describe(ev)
    assert text is not None and text.plain == "⚠ Kapsam adayı: app.lab.local"


async def test_layout_tab_labels_and_status_bar_visible(lab: Application) -> None:
    """Ekran görüntüsünde bulunan hatalar: "[D]ashboard" markup sanılıp "D" kayboluyordu;
    sekmeler tüm yüksekliği alıp durum çubuğunu ekran dışına itiyordu."""
    from textual.widgets import Tab

    tui = OrbisApp(lab)
    async with tui.run_test(size=(100, 28)) as pilot:
        await tui.workers.wait_for_complete()
        await settle(tui, pilot)
        labels = [str(getattr(t.label, "plain", t.label)) for t in tui.query(Tab)]
        assert labels == [label for _tab, _key, label, _pane in TABS]
        bar = tui.query_one(StatusBar)
        assert bar.region.height == 1 and bar.region.bottom == 28
        assert tui.query_one(TopBar).region.y == 0


async def test_tab_activation_without_pane_in_dom_is_ignored(lab: Application) -> None:
    """Kapanışta ekranlar DOM'dan sökülürken gelen etkinleşme iletisi uygulamayı çökertmemeli
    (CI'da ``NoMatches: '#pane-dashboard'`` görüldü)."""
    from types import SimpleNamespace

    tui = OrbisApp(lab)
    async with tui.run_test(size=(100, 28)) as pilot:
        await settle(tui, pilot)
        await tui.query_one("#pane-dashboard").remove()
        event = SimpleNamespace(pane=SimpleNamespace(id="dashboard"))
        tui.on_tabbed_content_tab_activated(event)  # type: ignore[arg-type]
        await settle(tui, pilot)
    assert tui.return_code in (None, 0)


async def test_settle_timeout_reports_rounds(lab: Application) -> None:
    """Zaman aşımı iletisi anlık durumla yetinmez: tur kaydı, aşama süreleri ve en yavaş turlar."""
    tui = OrbisApp(lab)
    async with tui.run_test(size=(100, 28)) as pilot:
        with pytest.raises(AssertionError) as info:
            await settle(tui, pilot, timeout=0)
        await settle(tui, pilot)
    text = str(info.value)
    assert "TUI sessizleşmedi" in text and "tur=1" in text
    assert "en yavaş turlar:" in text and "animasyon=" in text and "son turlar:" in text


async def test_worker_result_for_a_detached_pane_is_dropped(lab: Application) -> None:
    """Kapanışta biten worker'ın sonucu, sökülmüş ekrana uygulanmaz (CI dışında yerelde
    görüldü: öneriler yüklenirken çıkış → ``NoMatches '#suggestions'``)."""
    tui = OrbisApp(lab)
    async with tui.run_test(size=(100, 28)) as pilot:
        await settle(tui, pilot)
        pane = tui.pane("dashboard")
        applied: list[str] = []

        async def deliver_from_worker(tag: str) -> None:
            # gerçek bir thread worker (Textual bağlamı kopyalanır), uygulama üzerinde
            worker = tui.run_worker(lambda: pane.deliver(applied.append, tag), thread=True)
            await worker.wait()

        await deliver_from_worker("bağlı")
        await pane.remove()
        await deliver_from_worker("sökülmüş")
        await settle(tui, pilot)
    assert applied == ["bağlı"]


async def test_settle_reports_a_stuck_animation_wait(
    lab: Application, monkeypatch: pytest.MonkeyPatch
) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=(100, 28)) as pilot:
        await settle(tui, pilot)
        never = asyncio.Event()
        monkeypatch.setattr(tui.animator, "wait_until_complete", never.wait)
        with pytest.raises(AssertionError, match="animasyon bitmedi: çalışan="):
            await settle(tui, pilot, timeout=0.2)
        monkeypatch.undo()


async def test_settle_reports_a_stuck_worker_without_cancelling_it(lab: Application) -> None:
    tui = OrbisApp(lab)
    release = threading.Event()
    async with tui.run_test(size=(100, 28)) as pilot:
        await settle(tui, pilot)
        worker = tui.run_worker(lambda: release.wait(10), thread=True, name="takılı")
        with pytest.raises(AssertionError, match=r"worker bitmedi: \['default:takılı'\]"):
            await settle(tui, pilot, timeout=0.2)
        assert worker.is_running  # zaman aşımı worker'ı iptal etmedi
        release.set()
        await settle(tui, pilot)


async def test_tui_tests_run_without_animations(lab: Application) -> None:
    """Testler animasyonsuz (tests/conftest.py): sekme değişince alt çizgi animasyonu başlamaz,
    animatör beklemesi zamanlayıcıya bağlı kalmaz."""
    tui = OrbisApp(lab)
    assert tui.animation_level == "none"
    async with tui.run_test(size=(100, 28)) as pilot:
        await settle(tui, pilot)
        await pilot.press("w")
        assert list(tui.animator._animations) == []
        await settle(tui, pilot)
        assert tui.query_one(TabbedContent).active == "workflows"
