"""Ayarlar: workspace'ler (seçim), yapılandırma (salt okunur), dil, tema, araç sağlığı."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Static

from orbis.core.services.views import SettingsView
from orbis.i18n import _
from orbis.plugins.health import Health, HealthReport
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain

if TYPE_CHECKING:
    from orbis.tui.app import OrbisApp

HEALTH = {
    Health.OK: ("✔ OK", "green"),
    Health.WARN: ("⚠ WARN", "yellow"),
    Health.MISS: ("✖ MISS", "red"),
    Health.FAIL: ("✖ FAIL", "red"),
}


class SettingsPane(Pane):
    DEFAULT_CSS = """
    SettingsPane { padding: 0 1; }
    SettingsPane .title { text-style: bold; margin-top: 1; }
    SettingsPane .cols { height: auto; }
    SettingsPane .col { width: 1fr; height: auto; }
    SettingsPane DataTable { height: auto; max-height: 12; }
    SettingsPane #prefs { height: auto; }
    """
    workspaces: tuple[str, ...] = ()

    def compose(self) -> ComposeResult:
        with Horizontal(classes="cols"):
            with Vertical(classes="col"):
                yield Static(Text(_("Workspace'ler (Enter: bu oturumda aç)")), classes="title")
                yield table(_("Ad"), "", id_="workspaces")
            with Vertical(classes="col"):
                yield Static(Text(_("Arayüz")), classes="title")
                yield Static(Text("…"), id="prefs")
        yield Static(Text(_("Yapılandırma (config.toml, salt okunur)")), classes="title")
        yield table(_("Anahtar"), _("Değer"), id_="config", cursor=False)
        yield Static(Text(_("Araç sağlığı")), classes="title")
        yield table(_("Araç"), _("Durum"), _("Sürüm"), _("Açıklama"), id_="health", cursor=False)

    def action_new(self) -> None:
        self.controller.new_workspace()

    def fetch(self) -> SettingsView:
        return self.views.settings()

    def reload(self) -> None:
        super().reload()
        self.run_worker(self._health, thread=True, exclusive=True, group="health")

    def _health(self) -> None:
        try:
            reports = self.views.health()
        except Exception:
            reports = {}
        self.app.call_from_thread(self._show_health, reports)

    def _show_health(self, reports: dict[str, HealthReport]) -> None:
        t = self.query_one("#health", DataTable)
        t_rows: list[list[Text]] = []
        for tool, r in sorted(reports.items()):
            label, style = HEALTH.get(r.status, (str(r.status), ""))
            t_rows.append(row(tool, Text(label, style=style), r.version or "—", r.message))
        refill(t, t_rows)

    def show(self, data: SettingsView) -> None:
        self.workspaces = data.workspaces
        w = self.query_one("#workspaces", DataTable)
        w_rows: list[list[Text]] = []
        for name in data.workspaces:
            mark = Text("● " + _("açık"), style="green") if name == data.active else Text("")
            w_rows.append(row(name, mark))
        refill(w, w_rows)
        app = cast("OrbisApp", self.app)
        prefs = Text()
        for key, value in (
            (_("Dil"), f"{data.language}  (ORBIS_LANG / orbis config set ui.language)"),
            (_("Tema"), f"{app.theme}  (t)"),
            ("NO_COLOR", _("evet") if app.no_color else _("hayır")),
        ):
            prefs.append(f"{key}: ", style="bold")
            prefs.append_text(plain(value))
            prefs.append("\n")
        self.query_one("#prefs", Static).update(prefs)
        c = self.query_one("#config", DataTable)
        c_rows: list[list[Text]] = []
        for key, value in sorted(data.config.items()):
            c_rows.append(row(key, value))
        if not data.config:
            c_rows.append(row(_("(tanımlı değil)"), ""))
        refill(c, c_rows)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "workspaces" or event.cursor_row >= len(self.workspaces):
            return
        cast("OrbisApp", self.app).open_workspace(self.workspaces[event.cursor_row])
