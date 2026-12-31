"""Üretilmiş raporlar (workspace/reports)."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import DataTable, Static

from orbis.core.services.views import ReportRow
from orbis.i18n import _
from orbis.localtime import when
from orbis.tui.panes.base import Pane, refill, row, table


class ReportsPane(Pane):
    DEFAULT_CSS = """
    ReportsPane { padding: 0 1; }
    ReportsPane DataTable { height: 1fr; }
    ReportsPane #hint { height: auto; color: $text-muted; margin-top: 1; }
    """

    def compose(self) -> ComposeResult:
        yield table(_("Zaman"), _("Biçim"), _("Dosya"), "SHA-256", id_="reports-table")
        yield Static(Text(_("n: yeni rapor (md, html, json)")), id="hint")

    def action_new(self) -> None:
        self.controller.new_report()

    def fetch(self) -> list[ReportRow]:
        return self.views.reports()

    def show(self, data: list[ReportRow]) -> None:
        t = self.query_one("#reports-table", DataTable)
        t_rows: list[list[Text]] = []
        for r in data:
            t_rows.append(row(when(r.created_at), r.format, r.path, r.sha256[:16] + "…"))
        if not data:
            t_rows.append(row(_("Henüz rapor yok."), "", "", ""))
        refill(t, t_rows)
