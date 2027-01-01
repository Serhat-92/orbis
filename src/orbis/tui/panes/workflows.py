"""Workflow'lar: şablonlar, çalışmalar ve seçilen çalışmanın görev durumları."""

from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import DataTable, Static

from orbis.core.services.views import TemplateRow
from orbis.core.services.workflow_runs import RunView
from orbis.i18n import _
from orbis.localtime import when
from orbis.tui.fmt import state
from orbis.tui.panes.base import Pane, refill, row, table


@dataclass(frozen=True)
class WorkflowsData:
    templates: list[TemplateRow]
    runs: list[RunView]


class WorkflowsPane(Pane):
    DEFAULT_CSS = """
    WorkflowsPane { padding: 0 1; }
    WorkflowsPane .title { text-style: bold; margin-top: 1; }
    WorkflowsPane DataTable { height: auto; max-height: 12; }
    WorkflowsPane #tasks { height: 1fr; max-height: 100%; }
    """
    run_rows: list[RunView]

    def compose(self) -> ComposeResult:
        yield Static(Text(_("Şablonlar")), classes="title")
        yield table(_("Şablon"), _("Ad"), _("Zorunlu girdi"), id_="templates", cursor=False)
        yield Static(Text(_("Çalışmalar")), classes="title")
        yield table(_("Çalışma"), "Workflow", _("Durum"), _("Başlangıç"), _("Görev"), id_="runs")
        yield Static(Text(_("Görevler")), classes="title", id="tasks-title")
        yield table(
            _("Görev"),
            _("Durum"),
            _("Deneme"),
            _("Tarama"),
            _("Ayrıntı"),
            id_="tasks",
            cursor=False,
        )

    def fetch(self) -> WorkflowsData:
        return WorkflowsData(self.views.templates(), self.views.runs())

    def show(self, data: WorkflowsData) -> None:
        t = self.query_one("#templates", DataTable)
        t_rows: list[list[Text]] = []
        for tpl in data.templates:
            t_rows.append(row(tpl.name, tpl.title, ", ".join(tpl.required_inputs) or "—"))
        refill(t, t_rows)
        self.run_rows = data.runs
        r = self.query_one("#runs", DataTable)
        r_rows: list[list[Text]] = []
        for run in data.runs:
            done = sum(1 for x in run.tasks if x.status.value == "COMPLETED")
            r_rows.append(
                row(
                    run.short_id,
                    f"{run.workflow_id} v{run.workflow_version}",
                    state(run.status.value),
                    when(run.created_at),
                    f"{done}/{len(run.tasks)}",
                )
            )
        if not data.runs:
            r_rows.append(row(_("Henüz workflow çalışması yok."), "", "", "", ""))
        refill(r, r_rows)
        if data.runs:
            self._show_tasks(data.runs[0])

    def action_new(self) -> None:
        self.controller.new_workflow()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        rows = getattr(self, "run_rows", None)
        if event.data_table.id == "runs" and rows and event.cursor_row < len(rows):
            self.controller.run_actions(rows[event.cursor_row])

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        rows = getattr(self, "run_rows", None)
        if event.data_table.id == "runs" and rows and event.cursor_row < len(rows):
            self._show_tasks(rows[event.cursor_row])

    def _show_tasks(self, run: RunView) -> None:
        self.query_one("#tasks-title", Static).update(
            Text(_("Görevler")) + Text(f" · {run.short_id}", style="dim")
        )
        t = self.query_one("#tasks", DataTable)
        t_rows: list[list[Text]] = []
        for task in run.tasks:
            t_rows.append(
                row(
                    task.label,
                    state(task.status.value),
                    task.attempts,
                    task.scan_short_id or "—",
                    task.reason or "",
                )
            )
        refill(t, t_rows)
