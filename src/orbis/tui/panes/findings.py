"""Bulgular: liste, ayrıntı, kanıt zinciri, durum geçmişi."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import DataTable, Static

from orbis.core.services.views import FindingDetail, FindingsPage
from orbis.i18n import _, translate
from orbis.localtime import when
from orbis.reporting.model import Finding
from orbis.tui.fmt import severity
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain

FINDINGS_PAGE = 500  # büyük workspace: tablo sayfa sayfa (Faz 7 dal 6)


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

    page_limit = FINDINGS_PAGE
    more = 0

    def fetch(self) -> FindingsPage:
        return self.views.findings_page(self.page_limit)

    def show(self, page: FindingsPage) -> None:
        data = page.items
        self.rows = data
        self.more = page.total - len(data)
        t = self.query_one("#findings-table", DataTable)
        t_rows: list[list[Text]] = []
        for f in data:
            t_rows.append(
                row(
                    f.id,
                    severity(f.severity),
                    translate(f.title),
                    f.location,
                    f.confidence,
                    f.status,
                )
            )
        if self.more > 0:  # büyük workspace: sayfa sayfa (Faz 7 dal 6)
            label = _("… {n} bulgu daha — Enter: sonraki {page}").format(
                n=self.more, page=min(self.more, FINDINGS_PAGE)
            )
            t_rows.append(row("…", "", label, "", "", ""))
        refill(t, t_rows)
        if not data:
            self.query_one("#finding-detail", Static).update(Text(_("Bulgu yok.")))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        rows = getattr(self, "rows", None)
        more_row = rows is not None and self.more > 0 and event.cursor_row == len(rows)
        if event.data_table.id == "findings-table" and more_row:
            self.page_limit += FINDINGS_PAGE
            self.reload()
            return
        if event.data_table.id == "findings-table" and rows and event.cursor_row < len(rows):
            self.controller.finding_status(rows[event.cursor_row])

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "findings-table" or not getattr(self, "rows", None):
            return
        if event.cursor_row >= len(self.rows):  # "daha fazla" satırı
            return
        fid = self.rows[event.cursor_row].id
        self.run_worker(lambda: self._detail(fid), thread=True, exclusive=True, group="finding")

    def _detail(self, fid: str) -> None:
        detail = self.views.finding(fid)
        self.deliver(self._show_detail, detail)

    def _show_detail(self, d: FindingDetail) -> None:
        f = d.finding
        t = (
            plain(f"{f.id} · ", "bold")
            + severity(f.severity)
            + plain(f" · {translate(f.title)}", "bold")
        )
        t.append("\n")
        for key, value in (
            (_("Konum"), f.location),
            (_("Güven"), f.confidence),
            (_("Durum"), f.status + (f" — {f.note}" if f.note else "")),
            (_("Açıklama"), translate(f.description.strip()) if f.description else None),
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
