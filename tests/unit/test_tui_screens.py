"""TUI ekranları (Faz 5, faz-5/tui-screens): her ekran için Pilot testi ve metin snapshot'ı,
kötü niyetli banner/başlık (T9).

Snapshot: ekran, Textual'ın SVG ekran görüntüsüyle aynı çizimden düz metin olarak alınır;
zaman damgaları, geçici yollar ve özetler normalleştirilir. ``ORBIS_UPDATE_GOLDEN=1`` ile
yeniden üretilir (değişiklik gözden geçirilmelidir).
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console
from textual.widgets import DataTable, Input, Static, Tree

from orbis.core.application import Application
from orbis.plugins.health import Health, HealthReport
from orbis.tui.app import TABS, OrbisApp
from orbis.tui.panes.base import Pane
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState
from tests.report_fixtures import build, normalize
from tests.tui_support import focus, settle, wait_until

GOLDEN = Path(__file__).parents[1] / "golden" / "tui"
EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"
SIZE = (120, 40)


def fake_health(*_: Any) -> Any:
    async def health() -> dict[str, HealthReport]:
        def rep(tool: str, status: Health, version: str | None, msg: str) -> HealthReport:
            return HealthReport(tool, tool, True, version, True, msg, (), status, ())

        return {
            "nmap": rep("nmap", Health.OK, "7.993", "hazır"),
            "httpx": rep("httpx", Health.FAIL, None, "beklenmeyen sürüm çıktısı"),
        }

    return health


def screen_text(tui: OrbisApp, tmp: Path) -> str:
    """Ekranın o anki çizimi, düz metin (SVG ekran görüntüsüyle aynı kaynak)."""
    width, height = tui.size
    console = Console(
        width=width,
        height=height,
        file=io.StringIO(),
        force_terminal=True,
        color_system=None,
        record=True,
        legacy_windows=False,
        safe_box=False,
    )
    console.print(
        tui.screen._compositor.render_update(full=True, screen_stack=tui._background_screens)
    )
    text = normalize(console.export_text(), tmp)
    text = re.sub(r"\b\d{2}:\d{2}:\d{2}\b", "<hms>", text)
    text = re.sub(r"(Beginner|Advanced) ─ \d{2}:\d{2}", r"\1 ─ <clock>", text)
    text = re.sub(r"\b[0-9a-f]{16}…", "<sha>…", text)
    return "\n".join(line.rstrip() for line in text.splitlines()) + "\n"


def check_golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if os.environ.get("ORBIS_UPDATE_GOLDEN") == "1" or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert text == path.read_text(encoding="utf-8"), f"{name} snapshot'tan farklı"


@pytest.fixture
async def rich(
    app: Application,
    fake_web_tools: Path,
    wordlist: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Application:
    monkeypatch.setattr(app, "health", fake_health())
    await build(app, fake_web_tools, wordlist)
    source = tmp_path / "wrb.yaml"
    source.write_bytes(EK_D.read_bytes())
    store = app.workflow_runs
    store.create_run(load_workflow(source), source, {"target": "192.0.2.10"})
    store.transition_run("R-0001", RunState.RUNNING)
    store.add_task("R-0001", "services")
    store.transition_task("R-0001", "services", TaskState.WAITING_DEPS)
    store.transition_task("R-0001", "services", TaskState.AWAITING_APPROVAL, reason="onay bekliyor")
    app.reports.generate("html", "tui")
    return app


async def open_tab(tui: OrbisApp, pilot: Any, key: str) -> None:
    await pilot.press(key)
    await settle(tui, pilot)


# ------------------------------------------------------------------ her ekran
EXPECT = {
    "dashboard": ["Son taramalar", "0005", "COMPLETED", "Workflow R-0001", "Host: 1"],
    "assets": ["192.0.2.10", "18080/tcp http", "http://192.0.2.10:18080/admin", "UNVERIFIED"],
    "scans": ["0004", "ffuf", "Tarama 0005", "Kanıt dosyaları", "scans/0005/"],
    "workflows": ["web-recon-basic", "R-0001", "AWAITING_APPROVAL", "onay bekliyor"],
    "findings": ["F-0001", "Kanıt zinciri", "Durum geçmişi"],
    "reports": ["reports/tui.html", "html"],
    "scope": ["192.0.2.0/24", "include", "Kapsam kontrolü"],
    "settings": ["lab", "açık", "nmap", "✔ OK", "✖ FAIL", "(tanımlı değil)"],
}


@pytest.mark.parametrize(("tab", "key"), [(t, k) for t, k, *_ in TABS])
async def test_each_screen_pilot_and_snapshot(
    rich: Application, tmp_path: Path, tab: str, key: str
) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await settle(tui, pilot)
        await open_tab(tui, pilot, key)
        assert tui.active_tab == tab
        pane = tui.query_one(f"#pane-{tab}", Pane)
        assert pane.loaded
        text = screen_text(tui, tmp_path)
        for needle in EXPECT[tab]:
            assert needle in text, (tab, needle)
        assert "s3cr3t-token" not in text and "abc123" not in text  # T6 maskeleme
        check_golden(f"{tab}.txt", text)


# ------------------------------------------------------------------ etkileşim (okuma)
async def test_assets_tree_navigation_shows_details(rich: Application, tmp_path: Path) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "a")
        tree = tui.query_one("#tree", Tree)
        await focus(tui, pilot, tree)
        detail = tui.query_one("#detail", Static)
        assert "Zaman çizelgesi" in str(detail.render())
        assert "ilk görülme" in screen_text(tui, tmp_path)
        tree.cursor_line = 1  # ilk servis
        await settle(tui, pilot)
        assert "Ürün / Sürüm" in screen_text(tui, tmp_path)
        await pilot.press("down", "down")  # klavye: endpoint
        await wait_until(
            tui,
            pilot,
            lambda: "Durum kodu" in screen_text(tui, tmp_path),
            "ayrıntı endpoint'i gösteriyor",
            state=lambda: f"imleç={tree.cursor_line}",
        )


async def test_scan_detail_command_is_masked(rich: Application, tmp_path: Path) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "s")
        table = tui.query_one("#scans-table", DataTable)
        await focus(tui, pilot, table)
        await pilot.press("down")  # 0004 ffuf
        await wait_until(
            tui,
            pilot,
            lambda: "Tarama 0004" in screen_text(tui, tmp_path),
            "tarama ayrıntısı 0004'ü gösteriyor",
            state=lambda: f"imleç={table.cursor_row} satır={table.row_count}",
        )
        text = screen_text(tui, tmp_path)
        assert "Tarama 0004" in text and "***REDACTED***" in text
        assert "s3cr3t-token" not in text and "abc123" not in text


async def test_findings_selection_loads_history(rich: Application, tmp_path: Path) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "f")
        table = tui.query_one("#findings-table", DataTable)
        detail = tui.query_one("#finding-detail", Static)
        await focus(tui, pilot, table)
        # F-0002 ve false_positive tabloda zaten görünür: ekran metni seçimi kanıtlamaz (CI'da
        # bu bekleme seçimden önce geçti, ardından alınan ekran görüntüsü tablo yeniden
        # doldurulurken boş çıktı). Ayrıntı alanının kendisi denetlenir.
        await pilot.press("down")
        await wait_until(
            tui,
            pilot,
            lambda: str(detail.render()).startswith("F-0002 ·"),
            "bulgu ayrıntısı F-0002'yi gösteriyor",
            state=lambda: (
                f"imleç={table.cursor_row} satır={table.row_count} "
                f"ayrıntı={str(detail.render())[:60]!r}"
            ),
        )
        text = str(detail.render())
        assert "false_positive" in text and "Durum geçmişi" in text
        assert "özel 404 <i>sayfası</i>" in text  # durum notu, düz metin


def _seen(decision: Static) -> str:
    from orbis.i18n import language

    return f"karar={str(decision.render())!r} dil={language()!r}"


async def test_scope_check_from_screen(rich: Application) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "p")
        box = tui.query_one("#target", Input)
        await focus(tui, pilot, box)
        decision = tui.query_one("#decision", Static)
        await pilot.press(*"203.0.113.5", "enter")
        # Karar bir worker'da hesaplanır ve call_from_thread ile yazılır: karar görünene kadar
        await wait_until(tui, pilot, lambda: "203.0.113.5" in str(decision.render()), "ilk karar")
        # Ara sıra görülen başarısızlığın nedeni bilinmiyor: ileti ekrandaki kararı ve dili taşır.
        assert "REDDEDİLDİ" in str(decision.render()), _seen(decision)
        box.value = ""
        await pilot.press(*"192.0.2.10", "enter")
        await wait_until(tui, pilot, lambda: "192.0.2.10" in str(decision.render()), "ikinci karar")
        assert "İZİN VERİLDİ" in str(decision.render()), _seen(decision)
    # karar CLI'daki scope check gibi audit log'a yazıldı
    assert rich.audit.path.read_text().count('"event": "scope.decision"') >= 2


async def test_late_tab_activation_does_not_steal_focus_within_the_tab(
    rich: Application,
) -> None:
    """R16 (CI, test_scope_check_from_screen): Textual sekme etkinleşme iletisini geç ve birden
    çok yerden gönderebilir. Geç gelen ileti ``focus_main`` ile odağı, kullanıcının aynı sekmede
    seçtiği alandan ana tabloya geri alıyordu; ardından yazılan tuşlar tabloya gidiyordu."""
    from textual.widgets import TabbedContent

    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "p")
        box = tui.query_one("#target", Input)
        await focus(tui, pilot, box)
        tabs = tui.query_one(TabbedContent)
        tabs.post_message(
            TabbedContent.TabActivated(tabbed_content=tabs, tab=tabs.get_tab("scope"))
        )
        await settle(tui, pilot)
        assert tui.focused is box, f"odak={tui.focused!r}"
        # Başka sekmeden gelince odak yine ana tabloya geçer (klavyeyle gezinme, DoD 4). Odak
        # Input'tayken harf tuşu yazıya gider; sekme uygulama eylemiyle değiştirilir.
        tui.action_show_tab("assets")
        await settle(tui, pilot)
        assert tui.focused is not None and tui.pane("assets") in tui.focused.ancestors
        tui.action_show_tab("scope")
        await settle(tui, pilot)
        assert tui.focused is tui.query_one("#candidates", DataTable)


async def test_late_activation_of_another_tab_does_not_switch_back(rich: Application) -> None:
    """R16 (CI, test_scan_detail_command_is_masked): önceki sekmenin geç gelen etkinleşme iletisi
    odağı o sekmenin tablosuna veriyor, Textual da odağı izleyip sekmeyi geri değiştiriyordu
    (CI son durumu: ``sekme=dashboard odak=DataTable#suggestions``)."""
    from textual.widgets import TabbedContent

    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "s")
        table = tui.query_one("#scans-table", DataTable)
        await focus(tui, pilot, table)
        tabs = tui.query_one(TabbedContent)
        tabs.post_message(
            TabbedContent.TabActivated(tabbed_content=tabs, tab=tabs.get_tab("dashboard"))
        )
        await settle(tui, pilot)
        assert (tui.active_tab, tui.focused) == ("scans", table)


async def test_quick_tab_switches_end_on_the_last_tab(rich: Application) -> None:
    """Arada bekleme olmadan iki sekme değişimi: son istenen sekme açık ve odak onda kalır."""
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await settle(tui, pilot)
        for first, last, table_id in (
            ("assets", "scans", "#scans-table"),
            ("scans", "findings", "#findings-table"),
        ):
            tui.action_show_tab(first)
            tui.action_show_tab(last)
            await settle(tui, pilot)
            assert tui.active_tab == last
            assert tui.focused is tui.query_one(table_id, DataTable)


async def test_late_focus_in_a_left_tab_does_not_switch_back(rich: Application) -> None:
    """Odak ``call_later`` ile verilir: sekme o arada değişirse, bırakılan sekmedeki odak
    kullanıcıyı geri götürmez; sekmeyi yalnızca kullanıcı değiştirir."""
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "s")
        await open_tab(tui, pilot, "d")
        for _ in range(10):
            tui.set_focus(None)
            tui.pane("dashboard").focus_main()  # odak kuyrukta
            tui.action_show_tab("scans")
            await settle(tui, pilot)
            assert tui.active_tab == "scans"
            assert tui.focused is tui.query_one("#scans-table", DataTable)
            await open_tab(tui, pilot, "d")
            assert tui.active_tab == "dashboard"


async def test_settings_opens_another_workspace_in_session(
    rich: Application, isolated_home: Path
) -> None:
    rich.workspaces.init("ikinci")
    active = rich.workspaces.active().name
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "g")
        table = tui.query_one("#workspaces", DataTable)
        await focus(tui, pilot, table)
        names = [str(table.get_row_at(i)[0]) for i in range(table.row_count)]
        await pilot.press(*(["down"] * names.index("ikinci")), "enter")
        await wait_until(
            tui,
            pilot,
            lambda: tui.bridge.application.layout.name == "ikinci",
            "oturum ikinci workspace'e geçti",
            state=lambda: (
                f"imleç={table.cursor_row} workspace={tui.bridge.application.layout.name}"
            ),
        )
        assert tui.bridge.application.layout.name == "ikinci"
        assert tui.query_one("#topbar").workspace == "ikinci"  # type: ignore[attr-defined]
    assert rich.workspaces.active().name == active  # kalıcı aktif workspace değişmedi


async def test_data_events_refresh_open_screen_and_mark_others(rich: Application) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "s")
        await open_tab(tui, pilot, "a")
        scans = tui.query_one("#pane-scans", Pane)
        assert scans.loaded
        rich.bus.emit("asset.created", correlation_id="0009", data={"hosts": 1})
        await settle(tui, pilot)
        assert not scans.loaded  # açık değil: geçişte yenilenecek
        assert tui.query_one("#pane-assets", Pane).loaded


# ------------------------------------------------------------------ T9
@pytest.fixture
async def hostile(
    app: Application, fake_web_tools: Path, monkeypatch: pytest.MonkeyPatch
) -> Application:
    from orbis.adapters.base import ScanRequest
    from orbis.core.models.enums import TestType
    from orbis.scope.rules import RuleAction

    monkeypatch.setattr(app, "health", fake_health())
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    (fake_web_tools / "nmap-fixture").write_text("synthetic/nmap/7.993/hostile_banner.xml")
    (fake_web_tools / "fixture-httpx").write_text("synthetic/httpx/1.13/hostile.jsonl")
    for tool, target in (("nmap", "192.0.2.10"), ("httpx", "http://192.0.2.10:18080/")):
        p = await app.scans.prepare(tool, ScanRequest(targets=(target,)))
        await app.scans.execute(p, approved_via="--yes")
    return app


async def test_t9_hostile_banner_and_title_stay_plain_on_every_screen(
    hostile: Application, tmp_path: Path
) -> None:
    tui = OrbisApp(hostile)
    async with tui.run_test(size=SIZE) as pilot:
        seen = ""
        for _tab, key, *_rest in TABS:
            await open_tab(tui, pilot, key)
            seen += screen_text(tui, tmp_path)
        await open_tab(tui, pilot, "a")
        tree = tui.query_one("#tree", Tree)
        tree.focus()
        for line in range(tree.last_line + 1):  # her düğümün ayrıntı paneli
            tree.cursor_line = line
            await settle(tui, pilot)
            seen += screen_text(tui, tmp_path)
    # Banner markup'ı yorumlanmadı: köşeli parantezler olduğu gibi görünüyor
    assert "[bold red]Owned[/bold red]" in seen
    assert "[link=https://evil.example]x[/link]" in seen
    # ANSI/OSC 52/OSC 8 dizileri ve kontrol karakterleri ekrana ulaşmadı
    assert not re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", seen)
    assert "]52;" not in seen and "ZXZpbA" not in seen and "]8;;" not in seen
    assert "REDlink" in seen  # metnin kendisi kaldı, diziler atıldı


async def test_t9_rendered_segments_carry_no_injected_style(
    hostile: Application,
) -> None:
    """Markup yorumlansaydı 'Owned' kırmızı/kalın stil veya bağlantı taşırdı."""
    tui = OrbisApp(hostile)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "a")
        tree = tui.query_one("#tree", Tree)
        owned = []
        for line in range(tree.last_line + 1):
            tree.cursor_line = line
            await settle(tui, pilot)
            rendered = tui.query_one("#detail", Static).render()
            if "Owned" in str(getattr(rendered, "plain", rendered)):
                owned.append(rendered)
        assert owned  # SSH banner'ı ve httpx başlığı ayrıntı panelinde
        for rendered in owned:
            plain_text = str(getattr(rendered, "plain", rendered))
            assert "[bold red]Owned[/bold red]" in plain_text
            for span in getattr(rendered, "spans", []):
                style = str(span.style)
                assert "link" not in style and "blink" not in style and "red" not in style


async def test_assets_lists_correlation_suggestions(
    app: Application, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Korelasyon Seviye 3: açık öneri Varlıklar ağacında listelenir; TUI birleştirme yapmaz."""
    from orbis.core.models.enums import TestType
    from orbis.scope.rules import RuleAction
    from tests.conftest import FIXTURES

    monkeypatch.setattr(app, "health", fake_health())
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    app.scans.import_file("httpx", FIXTURES / "httpx/1.13/l3.jsonl")
    tui = OrbisApp(app)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "a")
        text = screen_text(tui, tmp_path)
        assert "Olası aynı varlıklar (öneri)" in text
        assert "≈ S-0001 192.0.2.10 ~ 192.0.2.11" in text
        tree = tui.query_one("#tree", Tree)
        tree.focus()
        leaf = next(n for n in tree.root.children[-1].children if getattr(n.data, "short_id", ""))
        tree.move_cursor(leaf)
        await settle(tui, pilot)
        detail = screen_text(tui, tmp_path)
        assert "orbis assets suggestions accept S-0001" in detail and "favicon" in detail
    assert app.correlation_suggestions.list("accepted") == []  # yalnızca listeleme


async def test_findings_table_pages(
    rich: Application, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Büyük workspace (Faz 7 dal 6): bulgu tablosu sayfa sayfa; Enter sonrakini yükler."""
    from orbis.tui.panes import findings as fp

    total = len(rich.findings.query(None, None))
    assert total >= 2
    monkeypatch.setattr(fp, "FINDINGS_PAGE", 1)
    monkeypatch.setattr(fp.FindingsPane, "page_limit", 1)
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "f")
        table = tui.query_one("#findings-table", DataTable)
        assert table.row_count == 2  # 1 bulgu + "daha fazla"
        assert f"{total - 1} bulgu daha" in screen_text(tui, tmp_path)
        await focus(tui, pilot, table)
        table.move_cursor(row=1)
        await pilot.press("enter")
        expected = min(total, 2) + (1 if total > 2 else 0)
        await wait_until(
            tui,
            pilot,
            lambda: table.row_count == expected,
            f"bulgu tablosu {expected} satır",
            state=lambda: f"satır={table.row_count} imleç={table.cursor_row}",
        )
        assert table.row_count == expected


async def test_asset_tree_pages(
    rich: Application, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from orbis.tui.panes import assets as ap

    # İkinci bir host (sahte nmap aynı çıktıyı verir; içe aktarma ile)
    rich.scans.import_file(
        "nmap", Path(__file__).parents[1] / "fixtures/synthetic/nmap/7.95/basic_services.xml"
    )
    total = len(rich.inventory.hosts())
    assert total >= 2
    monkeypatch.setattr(ap, "HOST_PAGE", 1)
    monkeypatch.setattr(ap.AssetsPane, "page_limit", 1)
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        await open_tab(tui, pilot, "a")
        tree = tui.query_one("#tree", Tree)
        hosts = [n for n in tree.root.children if type(n.data).__name__ == "HostNode"]
        assert len(hosts) == 1
        more = next(n for n in tree.root.children if isinstance(n.data, ap.More))
        assert f"{total - 1} host daha" in screen_text(tui, tmp_path)
        await focus(tui, pilot, tree)
        tree.move_cursor(more)
        await pilot.press("enter")

        def host_count() -> int:
            return sum(type(n.data).__name__ == "HostNode" for n in tree.root.children)

        await wait_until(
            tui,
            pilot,
            lambda: host_count() == min(total, 2),
            f"varlık ağacı {min(total, 2)} host",
            state=lambda: f"host={host_count()}",
        )
        hosts = [n for n in tree.root.children if type(n.data).__name__ == "HostNode"]
        assert len(hosts) == min(total, 2)


async def test_wait_until_timeout_names_the_condition_and_last_state(rich: Application) -> None:
    tui = OrbisApp(rich)
    async with tui.run_test(size=SIZE) as pilot:
        with pytest.raises(AssertionError) as exc:
            await wait_until(
                tui, pilot, lambda: False, "olmayacak koşul", timeout=0.2, state=lambda: "imleç=7"
            )
    message = str(exc.value)
    assert "olmayacak koşul" in message
    assert "son durum: imleç=7" in message
    assert "ekran=" in message and "odak=" in message and "worker=" in message
