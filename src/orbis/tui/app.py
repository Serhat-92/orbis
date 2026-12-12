"""orbis TUI uygulaması (spec 12.4). Ekran içerikleri ``faz-5/tui-screens`` dalında gelir; bu
dal iskeleti, kısayolları, yardım ekranını, temayı ve servis/olay köprüsünü kurar."""

from __future__ import annotations

from typing import ClassVar

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.widgets import RichLog, Static, TabbedContent, TabPane

from orbis.core.application import Application
from orbis.core.events import SCAN_PROGRESS
from orbis.i18n import _
from orbis.reporting.model import Summary
from orbis.tui.bridge import BusEvent, ServiceBridge, WorkspaceView
from orbis.tui.help import HelpScreen
from orbis.tui.text import plain
from orbis.tui.widgets import StatusBar, TopBar, describe

# Sekme kimliği, kısayol, etiket. Etiketler arayüz dilinde; kısayollar sabit (12.4 taslağı).
TABS: tuple[tuple[str, str, str], ...] = (
    ("dashboard", "d", _("[D]ashboard")),
    ("assets", "a", _("[A]ssets")),
    ("scans", "s", _("[S]cans")),
    ("workflows", "w", _("[W]orkflows")),
    ("findings", "f", _("[F]indings")),
    ("reports", "r", _("[R]eports")),
)
DARK, LIGHT = "textual-dark", "textual-light"


class OrbisApp(App[None]):
    TITLE = "orbis"
    CSS = """
    #tabs { height: 1fr; }
    #dashboard-body { padding: 1 2; }
    #summary { height: auto; margin-bottom: 1; }
    #events { height: 1fr; border: round $panel; }
    .placeholder { padding: 1 2; color: $text-muted; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        *(Binding(key, f"show_tab('{tab}')", label) for tab, key, label in TABS),
        Binding("question_mark", "help", _("Yardım (tüm kısayollar)")),
        Binding("t", "toggle_theme", _("Açık/koyu tema")),
        Binding("ctrl+r", "refresh", _("Yenile")),
        Binding("q", "quit", _("Çık")),
    ]

    def __init__(self, application: Application) -> None:
        super().__init__()
        self.bridge = ServiceBridge(application)
        self.theme = DARK

    # ------------------------------------------------------------------ yerleşim
    def compose(self) -> ComposeResult:
        yield TopBar(id="topbar")
        with TabbedContent(initial="dashboard", id="tabs"):
            for tab, _key, label in TABS:
                # Etiket düz metin: "[D]" markup olarak yorumlanıp harf kaybolmasın
                with TabPane(Content(label), id=tab):
                    if tab == "dashboard":
                        with Vertical(id="dashboard-body"):
                            yield Static(Text(_("Yükleniyor…")), id="summary")
                            yield RichLog(id="events", markup=False, wrap=True, max_lines=500)
                    else:
                        yield Static(
                            Text(_("Bu ekran bir sonraki geliştirme adımında eklenecek.")),
                            classes="placeholder",
                        )
        yield StatusBar(id="status")

    def on_mount(self) -> None:
        self.bridge.attach(self)
        self.load()

    def on_unmount(self) -> None:
        self.bridge.detach()

    # ------------------------------------------------------------------ veri (iş parçacığı)
    @work(thread=True, exclusive=True, group="load")
    def load(self) -> None:
        workspace = self.bridge.workspace()
        summary = self.bridge.summary()
        self.call_from_thread(self._show, workspace, summary)

    def _show(self, workspace: WorkspaceView, summary: Summary) -> None:
        bar = self.query_one(TopBar)
        bar.workspace, bar.mode = workspace.name, workspace.mode
        rows = (
            (_("Host"), summary.hosts),
            (_("Açık servis"), summary.services),
            (_("Endpoint"), summary.endpoints),
            (_("Tarama"), summary.scans),
            (_("Bulgu"), summary.findings),
            (_("Önceki çalışmaya göre değişiklik"), summary.changes or "—"),
        )
        text = Text()
        for label, value in rows:
            text.append(f"{label}: ", style="bold")
            text.append_text(plain(value))
            text.append("\n")
        self.query_one("#summary", Static).update(text)

    # ------------------------------------------------------------------ olaylar
    def on_bus_event(self, message: BusEvent) -> None:
        # İlerleme yalnızca durum çubuğunda; günlükte her satır bir olay olurdu
        if self.query_one(StatusBar).show(message.event) and message.event.type != SCAN_PROGRESS:
            line = describe(message.event)
            if line is not None:
                stamp = message.event.ts.astimezone().strftime("%H:%M:%S ")
                self.query_one("#events", RichLog).write(Text(stamp, style="dim") + line)
        if message.event.type in ("asset.created", "asset.updated", "parse.completed"):
            self.load()

    # ------------------------------------------------------------------ eylemler
    def action_show_tab(self, tab: str) -> None:
        self.query_one(TabbedContent).active = tab

    def action_help(self) -> None:
        if isinstance(self.screen, HelpScreen):
            return
        self.push_screen(HelpScreen(self.shortcuts()))

    def action_toggle_theme(self) -> None:
        self.theme = LIGHT if self.theme == DARK else DARK

    def action_refresh(self) -> None:
        self.load()

    def shortcuts(self) -> list[tuple[str, str]]:
        """Yardım ekranındaki liste: uygulamanın tüm bağlamaları (testte karşılaştırılır)."""
        out = []
        for b in self.BINDINGS:
            if not isinstance(b, Binding):
                continue
            key = "?" if b.key == "question_mark" else b.key
            out.append((key, b.description))
        return out
