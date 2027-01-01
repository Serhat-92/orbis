"""orbis TUI uygulaması (spec 12.4). Ekranlar okuma yapar; eylemler (onay, iptal, tarama
başlatma) ``faz-5/tui-actions`` dalında gelir."""

from __future__ import annotations

from typing import ClassVar

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.widgets import TabbedContent, TabPane

from orbis.core.application import Application
from orbis.core.events import SCAN_PROGRESS
from orbis.core.signals import on_hangup
from orbis.i18n import _
from orbis.tui.bridge import BusEvent, ServiceBridge, WorkspaceView
from orbis.tui.controller import Controller
from orbis.tui.help import HelpScreen
from orbis.tui.panes.assets import AssetsPane
from orbis.tui.panes.base import Pane
from orbis.tui.panes.dashboard import DashboardPane
from orbis.tui.panes.findings import FindingsPane
from orbis.tui.panes.reports import ReportsPane
from orbis.tui.panes.scans import ScansPane
from orbis.tui.panes.scope import ScopePane
from orbis.tui.panes.settings import SettingsPane
from orbis.tui.panes.workflows import WorkflowsPane
from orbis.tui.widgets import StatusBar, TopBar, describe

# Sekme kimliği, kısayol, etiket, ekran. Kısayollar sabit (12.4 taslağı + Scope, Settings).
TABS: tuple[tuple[str, str, str, type[Pane]], ...] = (
    ("dashboard", "d", _("[D]ashboard"), DashboardPane),
    ("assets", "a", _("[A]ssets"), AssetsPane),
    ("scans", "s", _("[S]cans"), ScansPane),
    ("workflows", "w", _("[W]orkflows"), WorkflowsPane),
    ("findings", "f", _("[F]indings"), FindingsPane),
    ("reports", "r", _("[R]eports"), ReportsPane),
    ("scope", "p", _("Sco[p]e"), ScopePane),
    ("settings", "g", _("Settin[g]s"), SettingsPane),
)
DARK, LIGHT = "textual-dark", "textual-light"
# Envanteri, taramaları veya workflow'ları değiştiren olaylar: açık ekranlar yenilenir.
DATA_EVENTS = (
    "parse.completed",
    "parse.failed",
    "asset.created",
    "asset.updated",
    "scope.candidate_found",
    "workflow.task_state_changed",
    "workflow.run_state_changed",
    "scan.state_changed",
)


class Tabs(TabbedContent):
    """Sekmeyi yalnızca kullanıcı değiştirir (tuş, fare); odak değiştirmez.

    Textual, bir sekmedeki widget odak alınca o sekmeye geçer. Odak iletisi geç işlenirse
    kullanıcı çoktan başka sekmeye geçmiş olabilir ve geri atılırdı (R16)."""

    def on_tab_pane_focused(self, event: TabPane.Focused) -> None:
        event.stop()
        event.prevent_default()


class OrbisApp(Controller, App[None]):
    TITLE = "orbis"
    CSS = """
    #tabs { height: 1fr; }
    TabPane { padding: 0; }
    .hint { color: $text-muted; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        *(Binding(key, f"show_tab('{tab}')", label) for tab, key, label, _pane in TABS),
        Binding("n", "new", _("Yeni (tarama, workflow, kural, rapor, workspace)")),
        Binding("question_mark", "help", _("Yardım (tüm kısayollar)")),
        Binding("t", "toggle_theme", _("Açık/koyu tema")),
        Binding("ctrl+r", "refresh", _("Yenile")),
        Binding("q", "quit", _("Çık")),
    ]

    def __init__(self, application: Application) -> None:
        super().__init__()
        self.bridge = ServiceBridge(application)
        self._owned: list[Application] = []  # TUI'nin açtığı workspace'ler (kapanışta kapatılır)
        self.theme = DARK

    # ------------------------------------------------------------------ yerleşim
    def compose(self) -> ComposeResult:
        yield TopBar(id="topbar")
        with Tabs(initial="dashboard", id="tabs"):
            for tab, _key, label, pane in TABS:
                # Etiket düz metin: "[D]" markup olarak yorumlanıp harf kaybolmasın
                with TabPane(Content(label), id=tab):
                    yield pane(id=f"pane-{tab}")
        yield StatusBar(id="status")

    def on_mount(self) -> None:
        # Terminal kapandı: uygulama kapanır, süren tarama ya da workflow iptal edilir
        self._remove_hangup = on_hangup(self.exit)
        self.bridge.attach(self)
        self.load_workspace()
        self.pane("dashboard").reload()

    def on_unmount(self) -> None:
        self._remove_hangup()
        self.bridge.detach()
        for application in self._owned:
            application.close()

    def pane(self, tab: str) -> Pane:
        return self.query_one(f"#pane-{tab}", Pane)

    @property
    def active_tab(self) -> str:
        return self.query_one(TabbedContent).active

    # ------------------------------------------------------------------ veri (iş parçacığı)
    @work(thread=True, exclusive=True, group="workspace")
    def load_workspace(self) -> None:
        workspace = self.bridge.workspace()
        self.call_from_thread(self._show_workspace, workspace)

    def _show_workspace(self, workspace: WorkspaceView) -> None:
        if not self.is_running:  # kapanış: üst çubuk sökülmüş olabilir (bkz. Pane.deliver)
            return
        bar = self.query_one(TopBar)
        bar.workspace, bar.mode = workspace.name, workspace.mode

    def open_workspace(self, name: str) -> None:
        """Başka bir workspace'i bu oturumda aç (aktif workspace ayarı değişmez)."""
        if name == self.bridge.application.layout.name:
            return
        application = Application(workspace=name)
        self._owned.append(application)
        self.bridge.detach()
        self.bridge = ServiceBridge(application)
        self.bridge.attach(self)
        for tab, *_rest in TABS:
            self.pane(tab).loaded = False
        self.load_workspace()
        self.pane(self.active_tab).reload()
        self.notify(_("Workspace açıldı: {name}").format(name=name))

    # ------------------------------------------------------------------ olaylar
    def on_bus_event(self, message: BusEvent) -> None:
        event = message.event
        handler = getattr(self.screen, "orbis_event", None)
        if callable(handler):  # canlı tarama / workflow ekranı
            handler(event)
        # İlerleme yalnızca durum çubuğunda; günlükte her satır bir olay olurdu
        if self.query_one(StatusBar).show(event) and event.type != SCAN_PROGRESS:
            line = describe(event)
            if line is not None:
                stamp = event.ts.astimezone().strftime("%H:%M:%S ")
                dashboard = self.pane("dashboard")
                assert isinstance(dashboard, DashboardPane)  # noqa: S101
                dashboard.log_event(Text(stamp, style="dim") + line)
        if event.type in DATA_EVENTS:
            for tab, *_rest in TABS:
                pane = self.pane(tab)
                if tab == self.active_tab:
                    pane.reload()
                else:
                    pane.loaded = False  # sekmeye geçildiğinde yeniden yüklenir

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        tab = event.pane.id or ""
        # Etkinleşme iletisi ekran DOM'dan sökülürken (kapanış) işlenebilir: ekran yoksa
        # yapılacak iş de yok. CI'da kapanışta NoMatches ile uygulama çöktü.
        pane = next(iter(self.query(f"#pane-{tab}").results(Pane)), None)
        if pane is None:
            return
        # İleti geç gelebilir: sekme artık etkin değilse işlenmez. Yoksa odak bırakılan sekmeye
        # veriliyor, kullanıcı oraya geri dönüyordu (R16; CI: sekme=dashboard).
        if tab != event.tabbed_content.active:
            return
        if not pane.loaded:
            pane.reload()
        pane.focus_main()

    # ------------------------------------------------------------------ eylemler
    def action_new(self) -> None:
        handler = getattr(self.pane(self.active_tab), "action_new", None)
        if callable(handler):
            handler()
        else:
            self.notify(_("Bu ekranda yeni kayıt oluşturulmaz."), severity="information")

    def action_show_tab(self, tab: str) -> None:
        self.query_one(TabbedContent).active = tab

    def action_help(self) -> None:
        if isinstance(self.screen, HelpScreen):
            return
        self.push_screen(HelpScreen(self.shortcuts()))

    def action_toggle_theme(self) -> None:
        self.theme = LIGHT if self.theme == DARK else DARK

    def action_refresh(self) -> None:
        self.load_workspace()
        self.pane(self.active_tab).reload()

    def shortcuts(self) -> list[tuple[str, str]]:
        """Yardım ekranındaki liste: uygulamanın tüm bağlamaları (testte karşılaştırılır)."""
        out = []
        for b in self.BINDINGS:
            if not isinstance(b, Binding):
                continue
            key = "?" if b.key == "question_mark" else b.key
            out.append((key, b.description))
        return out
