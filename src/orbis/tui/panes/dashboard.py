"""Dashboard: workspace özeti, son taramalar, çalışan işler, öneriler, canlı olay günlüğü."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, RichLog, Static

from orbis.core.services.views import Overview, SuggestionRow
from orbis.i18n import _, pgettext, translate
from orbis.localtime import when
from orbis.tui.fmt import state
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain


class DashboardPane(Pane):
    DEFAULT_CSS = """
    DashboardPane { padding: 0 1; }
    DashboardPane .cols { height: auto; max-height: 14; }
    DashboardPane .col { width: 1fr; height: auto; }
    DashboardPane #summary { height: auto; }
    DashboardPane .title { text-style: bold; margin-top: 1; }
    DashboardPane DataTable { height: auto; max-height: 10; }
    DashboardPane #events { height: 1fr; min-height: 4; border: round $panel; }
    """

    def compose(self) -> ComposeResult:
        with Horizontal(classes="cols"):
            with Vertical(classes="col"):
                yield Static(Text(_("Özet")), classes="title")
                yield Static(Text(_("Yükleniyor…")), id="summary")
                yield Static(Text(_("Çalışan işler")), classes="title")
                yield Static(Text("—"), id="running")
            with Vertical(classes="col"):
                yield Static(Text(_("Son taramalar")), classes="title")
                yield table(
                    _("Tarama"), _("Zaman"), _("Araç"), _("Durum"), id_="recent", cursor=False
                )
        yield Static(Text(_("Öneriler")), classes="title")
        yield table(_("Adaptör"), _("Hedef"), _("Gerekçe"), id_="suggestions")
        yield Static(Text(_("Enter: seçilen öneriyi önizle")), classes="hint")
        yield Static(Text(_("Olaylar")), classes="title")
        yield RichLog(id="events", markup=False, wrap=True, max_lines=500)

    def fetch(self) -> Overview:
        return self.views.overview()

    _overview: Overview | None = None
    _changes: str | None = None  # None: henüz yüklenmedi

    def reload(self) -> None:
        self._changes = None
        super().reload()
        self.run_worker(self._suggest, thread=True, exclusive=True, group="suggestions")
        self.run_worker(self._load_changes, thread=True, exclusive=True, group="changes")

    def _load_changes(self) -> None:
        """Son iki çalışmanın farkı (büyük workspace'te saniyeler): pano onu beklemez."""
        try:
            value = self.views.changes_summary() or "—"
        except Exception:  # özet yardımcıdır; ekranı bozmamalı
            value = "—"
        self.deliver(self._show_changes, value)

    def _show_changes(self, value: str) -> None:
        self._changes = value
        if self._overview is not None:
            self._render_summary(self._overview)

    def _suggest(self) -> None:
        try:
            items = self.views.suggestions()
        except Exception:  # öneriler yardımcıdır; ekranı bozmamalı
            items = []
        self.deliver(self._show_suggestions, items)

    suggestion_rows: list[SuggestionRow] = []  # noqa: RUF012 — örnek başına yeniden atanır

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "suggestions" and event.cursor_row < len(self.suggestion_rows):
            self.controller.launch_suggestion(self.suggestion_rows[event.cursor_row])

    def _show_suggestions(self, items: list[SuggestionRow]) -> None:
        self.suggestion_rows = items[:6]
        t = self.query_one("#suggestions", DataTable)
        t_rows: list[list[Text]] = []
        for s in items[:6]:
            t_rows.append(row(f"{s.adapter} ({s.profile})", s.target, translate(s.reason)))
        if not items:
            t_rows.append(row(_("Şu an öneri yok."), "", ""))
        refill(t, t_rows)

    def show(self, data: Overview) -> None:
        self._overview = data
        self._render_summary(data)

        running = Text()
        for sc in data.running:
            running.append_text(plain(f"{sc.short_id} {sc.tool} {' '.join(sc.targets)} "))
            running.append_text(state(sc.state))
            running.append("\n")
        for run_id in data.waiting_runs:
            running.append_text(plain(_("Workflow {run}: devam ediyor").format(run=run_id)))
            running.append("\n")
        self.query_one("#running", Static).update(running if running.plain else Text("—"))

        t = self.query_one("#recent", DataTable)
        t_rows: list[list[Text]] = []
        for sc in data.recent:
            t_rows.append(row(sc.short_id, when(sc.created_at), sc.tool, state(sc.state)))
        refill(t, t_rows)

    def _render_summary(self, data: Overview) -> None:
        s = data.summary
        rows = (
            (_("Host"), s.hosts),
            (_("Açık servis"), s.services),
            (_("Endpoint"), s.endpoints),
            (pgettext("sayı", "Tarama"), s.scans),
            (_("Bulgu"), s.findings),
            (_("Önceki çalışmaya göre değişiklik"), self._changes or "…"),
        )
        text = Text()
        for label, value in rows:
            text.append(f"{label}: ", style="bold")
            text.append_text(plain(value))
            text.append("\n")
        self.query_one("#summary", Static).update(text)

    def log_event(self, line: Text) -> None:
        self.query_one("#events", RichLog).write(line)
