"""Üst bar ve alt durum çubuğu (spec 12.4 taslağı)."""

from __future__ import annotations

from datetime import datetime

from rich.text import Text
from textual.reactive import reactive
from textual.widgets import Static

from orbis.core.events import (
    APPROVAL_REQUESTED,
    ASSET_CREATED,
    SCAN_PROGRESS,
    SCAN_STATE_CHANGED,
    SCOPE_CANDIDATE_FOUND,
    WORKFLOW_TASK_STATE_CHANGED,
    Event,
)
from orbis.i18n import _
from orbis.tui.text import plain

MODES = {"beginner": "Beginner", "advanced": "Advanced"}


class TopBar(Static):
    """``orbis ─ <workspace> ─ <mod> ─ SS:DD``"""

    DEFAULT_CSS = """
    TopBar { height: 1; background: $primary; color: $text; padding: 0 1; }
    """
    workspace: reactive[str] = reactive("…")
    mode: reactive[str] = reactive("")
    clock: reactive[str] = reactive("")

    def on_mount(self) -> None:
        self._tick()
        self.set_interval(1, self._tick)

    def _tick(self) -> None:
        self.clock = datetime.now().strftime("%H:%M")

    def render(self) -> Text:
        t = Text()
        t.append("orbis", style="bold")
        t.append(" ─ ")
        t.append_text(plain(self.workspace))
        if self.mode:
            t.append(" ─ ")
            t.append(MODES.get(self.mode, self.mode))
        t.append(" ─ " + self.clock)
        return t


def describe(event: Event) -> Text | None:
    """Durum çubuğu ve olay günlüğü için kısa, düz metin açıklama (dış veri ``plain``)."""
    d, cid = event.data, event.correlation_id or ""
    if event.type == SCAN_STATE_CHANGED:
        return plain(_("Tarama {id}: {state}").format(id=cid, state=d.get("to", "")))
    if event.type == SCAN_PROGRESS:
        if "percent" in d:
            return plain(_("Tarama {id}: %{percent}").format(id=cid, percent=f"{d['percent']:g}"))
        return plain(
            _("Tarama {id}: {done}/{total}").format(
                id=cid, done=d.get("done"), total=d.get("total")
            )
        )
    if event.type == ASSET_CREATED:
        n = sum(v for v in d.values() if isinstance(v, int))
        return plain(_("Tarama {id}: {n} yeni varlık").format(id=cid, n=n))
    if event.type == SCOPE_CANDIDATE_FOUND:
        return plain(_("⚠ Kapsam adayı: {value}").format(value=d.get("value", "")))
    if event.type == APPROVAL_REQUESTED:
        what = d.get("scan") or "{}/{}".format(d.get("run", ""), d.get("step", ""))
        return plain(_("Onay bekliyor: {what}").format(what=what))
    if event.type == WORKFLOW_TASK_STATE_CHANGED:
        label = d.get("step", "") + (f"[{d['item']}]" if d.get("item") else "")
        return plain(
            _("Workflow {run} · {task}: {state}").format(
                run=d.get("run", ""), task=label, state=d.get("new", "")
            )
        )
    return None


class StatusBar(Static):
    """Son anlamlı olay; çalışan tarama ve ilerlemesi."""

    DEFAULT_CSS = """
    StatusBar { height: 1; background: $panel; padding: 0 1; }
    """
    message: reactive[Text] = reactive(Text(""))

    def on_mount(self) -> None:
        self.message = Text(_("Hazır. Kısayollar için ?"), style="dim")

    def show(self, event: Event) -> bool:
        text = describe(event)
        if text is None:
            return False
        self.message = text
        return True

    def render(self) -> Text:
        return self.message
