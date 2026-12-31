"""Tarama geçmişi ve ayrıntısı: komut (maskeli), ham çıktı yolu, kanıt dosyaları."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import DataTable, Static

from orbis.core.services.views import ScanRow
from orbis.i18n import _
from orbis.localtime import when
from orbis.tui.fmt import state
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain


class ScansPane(Pane):
    DEFAULT_CSS = """
    ScansPane DataTable { height: 1fr; }
    ScansPane VerticalScroll { height: 1fr; border: round $panel; padding: 0 1; }
    """
    rows: list[ScanRow]

    def compose(self) -> ComposeResult:
        yield table(
            _("Tarama"), _("Zaman"), _("Araç"), _("Profil"), _("Hedef(ler)"), _("Durum"),
            _("Ayrıştırma"), _("Risk"), id_="scans-table",
        )  # fmt: skip
        with VerticalScroll():
            yield Static(Text(_("Ayrıntı için bir tarama seçin.")), id="scan-detail")

    def action_new(self) -> None:
        self.controller.new_scan()

    def fetch(self) -> list[ScanRow]:
        return self.views.scans()

    def show(self, data: list[ScanRow]) -> None:
        self.rows = data
        t = self.query_one("#scans-table", DataTable)
        t_rows: list[list[Text]] = []
        for s in data:
            t_rows.append(
                row(
                    s.short_id,
                    when(s.created_at),
                    f"{s.tool} {s.tool_version or ''}".strip(),
                    s.profile,
                    " ".join(s.targets),
                    state(s.state),
                    s.parse_status,
                    s.risk,
                )
            )
        refill(t, t_rows)
        if not data:
            self.query_one("#scan-detail", Static).update(Text(_("Henüz tarama yok.")))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "scans-table" or not getattr(self, "rows", None):
            return
        s = self.rows[event.cursor_row]
        t = plain(_("Tarama {id}").format(id=s.short_id), "bold") + Text("\n")
        for key, value in (
            (_("Komut"), s.command or "—"),
            (_("Ham çıktı"), s.workdir + "/"),
            (_("Çıkış kodu"), s.exit_code),
            (_("Neden"), s.failure_reason),
            (_("Kaynak"), _("içe aktarım") if s.origin == "import" else s.origin),
            (_("Bitiş"), when(s.finished_at)),
        ):
            t.append(f"{key}: ", style="bold")
            t.append_text(plain("—" if value is None else value))
            t.append("\n")
        if s.evidence:
            t.append("\n" + _("Kanıt dosyaları") + "\n", style="bold")
            for ev in s.evidence:
                t.append_text(plain(f"  {ev.path}  {ev.size} B  {ev.role}"))
                t.append("\n")
                t.append_text(plain(f"    SHA-256 {ev.sha256}", "dim"))
                t.append("\n")
        self.query_one("#scan-detail", Static).update(t)
