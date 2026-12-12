"""Kapsam: kurallar, adaylar ve ``scope check`` (karar audit log'a yazılır, hiçbir şey çalışmaz)."""

from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import DataTable, Input, Select, Static

from orbis.core.exceptions import OrbisError
from orbis.core.models.enums import TestType
from orbis.core.services.candidates import CandidateList
from orbis.i18n import _
from orbis.scope.evaluator import ScopeDecision
from orbis.scope.rules import RuleAction, ScopeRule
from orbis.tui.fmt import when
from orbis.tui.panes.base import Pane, refill, row, table
from orbis.tui.text import plain


@dataclass(frozen=True)
class ScopeData:
    rules: list[ScopeRule]
    candidates: CandidateList


class ScopePane(Pane):
    DEFAULT_CSS = """
    ScopePane { padding: 0 1; }
    ScopePane .title { text-style: bold; margin-top: 1; }
    ScopePane DataTable { height: auto; max-height: 10; }
    ScopePane Horizontal { height: auto; }
    ScopePane Input { width: 2fr; }
    ScopePane Select { width: 1fr; }
    ScopePane #decision { height: auto; }
    """

    def compose(self) -> ComposeResult:
        yield Static(Text(_("Kapsam kuralları")), classes="title")
        yield table(
            "ID", _("Eylem"), _("Tür"), _("Değer"), _("Test türleri"), _("Not"),
            id_="rules", cursor=False,
        )  # fmt: skip
        yield Static(Text(_("Kapsam adayları")), classes="title")
        yield table(_("Tür"), _("Değer"), _("İlişkili"), _("İlk görülme"), id_="candidates")
        yield Static(Text(_("Enter: adayı kapsama al / hariç tut · n: yeni kural")), classes="hint")
        yield Static(Text(_("Kapsam kontrolü (hiçbir şey çalıştırmaz)")), classes="title")
        with Horizontal():
            yield Input(placeholder=_("IP, CIDR, alan adı veya URL"), id="target")
            yield Select(
                [(t.value, t.value) for t in TestType],
                value=TestType.ACTIVE_DISCOVERY.value,
                allow_blank=False,
                id="test-type",
            )
        yield Static(Text(""), id="decision")

    candidate_rows: list[tuple[str, str]] = []  # noqa: RUF012 — örnek başına yeniden atanır

    def action_new(self) -> None:
        self.controller.new_rule()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        rows = self.candidate_rows
        if event.data_table.id == "candidates" and event.cursor_row < len(rows):
            value, related = rows[event.cursor_row]
            self.controller.candidate(value, related)

    def fetch(self) -> ScopeData:
        return ScopeData(self.views.scope_rules(), self.views.candidates())

    def show(self, data: ScopeData) -> None:
        t = self.query_one("#rules", DataTable)
        t_rows: list[list[Text]] = []
        for r in data.rules:
            action = Text(
                r.action.value, style="green" if r.action is RuleAction.INCLUDE else "red"
            )
            t_rows.append(
                row(r.id, action, r.kind.value, r.value, ", ".join(r.tests), r.note or "")
            )
        if not data.rules:
            t_rows.append(row(_("Kapsam boş — varsayılan ret."), "", "", "", "", ""))
        refill(t, t_rows)
        c = self.query_one("#candidates", DataTable)
        c_rows: list[list[Text]] = []
        self.candidate_rows = [(c.value, ", ".join(c.related)) for c in data.candidates.items]
        for item in data.candidates.items:
            c_rows.append(
                row(item.kind, item.value, ", ".join(item.related) or "—", when(item.first_seen))
            )
        for parent, n in data.candidates.wildcard_hidden.items():
            c_rows.append(row("wildcard", f"*.{parent}", _("{n} ad gizlendi").format(n=n), ""))
        if not data.candidates.items and not data.candidates.wildcard_hidden:
            c_rows.append(row(_("Kapsam kararı bekleyen aday yok."), "", "", ""))
        refill(c, c_rows)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        target = event.value.strip()
        if not target:
            return
        test_type = TestType(str(self.query_one("#test-type", Select).value))
        self.run_worker(
            lambda: self._check(target, test_type), thread=True, exclusive=True, group="check"
        )

    def _check(self, target: str, test_type: TestType) -> None:
        try:
            decision: ScopeDecision | OrbisError = self.views.scope_check(target, test_type)
        except OrbisError as exc:
            decision = exc
        self.app.call_from_thread(self._show_decision, decision)

    def _show_decision(self, d: ScopeDecision | OrbisError) -> None:
        out = self.query_one("#decision", Static)
        if isinstance(d, OrbisError):
            out.update(plain(f"✖ {d.code} {d.what}", "red"))
            return
        t = (
            Text(_("✔ İZİN VERİLDİ"), style="bold green")
            if d.allowed
            else Text(_("✖ REDDEDİLDİ"), style="bold red")
        )
        t.append("  ")
        t.append_text(plain(f"{d.target} · {d.test_type.value} · {d.reason}"))
        if d.matched_rule_ids:
            t.append_text(plain(" · " + ", ".join(d.matched_rule_ids), "dim"))
        out.update(t)
