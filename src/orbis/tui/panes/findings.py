"""Bulgular: liste, ayrıntı, kanıt zinciri, durum geçmişi."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import DataTable, Static

from orbis.core.services.views import FindingDetail
from orbis.i18n import _
from orbis.reporting.model import Finding
from orbis.tui.fmt import severity, when
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain


class FindingsPane(Pane):
    DEFAULT_CSS = """
    FindingsPane DataTable { height: 1fr; }
    FindingsPane VerticalScroll { height: 1fr; border: round $panel; padding: 0 1; }
    """
    rows: list[Finding]

    def compose(self) -> ComposeResult:
        yield table(
            "ID", _("Önem"), _("Başlık"), _("Konum"), _("Güven"), _("Durum"), id_="findings-table"
        )
        with VerticalScroll():
            yield Static(Text(_("Ayrıntı için bir bulgu seçin.")), id="finding-detail")

    def fetch(self) -> list[Finding]:
        return self.views.findings()

    def show(self, data: list[Finding]) -> None:
        self.rows = data
        t = self.query_one("#findings-table", DataTable)
        t_rows: list[list[Text]] = []
        for f in data:
            t_rows.append(
                row(f.id, severity(f.severity), f.title, f.location, f.confidence, f.status)
            )
        refill(t, t_rows)
        if not data:
            self.query_one("#finding-detail", Static).update(Text(_("Bulgu yok.")))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        rows = getattr(self, "rows", None)
        if event.data_table.id == "findings-table" and rows and event.cursor_row < len(rows):
            self.controller.finding_status(rows[event.cursor_row])

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "findings-table" or not getattr(self, "rows", None):
            return
        fid = self.rows[event.cursor_row].id
        self.run_worker(lambda: self._detail(fid), thread=True, exclusive=True, group="finding")

    def _detail(self, fid: str) -> None:
        detail = self.views.finding(fid)
        self.app.call_from_thread(self._show_detail, detail)

    def _show_detail(self, d: FindingDetail) -> None:
        f = d.finding
        t = plain(f"{f.id} · ", "bold") + severity(f.severity) + plain(f" · {f.title}", "bold")
        t.append("\n")
        for key, value in (
            (_("Konum"), f.location),
            (_("Güven"), f.confidence),
            (_("Durum"), f.status + (f" — {f.note}" if f.note else "")),
            (_("Açıklama"), f.description),
        ):
            t.append(f"{key}: ", style="bold")
            t.append_text(plain("—" if value is None else value))
            t.append("\n")
        t.append("\n" + _("Kanıt zinciri") + "\n", style="bold")
        for e in f.evidence:
            t.append_text(plain(f"  {e.path} ({e.locator or '—'}) — {e.tool}, {e.scan}"))
            t.append("\n")
            if e.command:
                t.append_text(plain(f"    $ {e.command}", "dim"))
                t.append("\n")
        t.append("\n" + _("Durum geçmişi") + "\n", style="bold")
        if not d.history:
            t.append("  —\n", style="dim")
        for c in d.history:
            t.append_text(plain(f"  {when(c.at)}  {c.old} → {c.new}  ({c.actor})"))
            if c.note:
                t.append_text(plain(f"  {c.note}", "dim"))
            t.append("\n")
        self.query_one("#finding-detail", Static).update(t)
