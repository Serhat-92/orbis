"""Ekranlar için ortak biçimlendirme: tarih, işaretler. Renk hiçbir zaman tek başına bilgi
taşımaz (spec 12.7): her işaretin bir sembolü ve/veya metni vardır."""

from __future__ import annotations

from datetime import UTC, datetime

from rich.text import Text

from orbis.i18n import N_, translate
from orbis.tui.text import plain

SEVERITY = {
    "critical": ("◆◆", "bold red"),
    "high": ("◆", "red"),
    "medium": ("▲", "yellow"),
    "low": ("▽", "cyan"),
    "info": ("ℹ", "dim"),
}
SCOPE = {
    "in_scope": ("●", "green", N_("kapsam içi")),
    "candidate": ("?", "yellow", N_("kapsam adayı")),
    "excluded": ("✖", "red", N_("hariç")),
    "out_of_scope": ("○", "dim", N_("kapsam dışı")),
}
DIFF_STYLE = {"NEW": "green", "CHANGED": "yellow", "REMOVED": "red", "UNVERIFIED": "magenta"}
STATE_STYLE = {
    "COMPLETED": "green",
    "FAILED": "red",
    "TIMEOUT": "red",
    "REJECTED": "red",
    "CANCELLED": "yellow",
    "RUNNING": "cyan",
    "PAUSED": "yellow",
    "AWAITING_APPROVAL": "yellow",
}


def when(value: datetime | None) -> str:
    if value is None:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone().strftime("%Y-%m-%d %H:%M")


def severity(sev: str) -> Text:
    mark, style = SEVERITY.get(sev, ("•", ""))
    return Text(f"{mark} ", style=style) + plain(sev, style)


def scope_mark(status: str) -> Text:
    mark, style, _label = SCOPE.get(status, ("•", "", status))
    return Text(mark, style=style)


def scope_text(status: str) -> Text:
    mark, style, label = SCOPE.get(status, ("•", "", status))
    return Text(f"{mark} ", style=style) + plain(translate(label) + f" ({status})")


def diff_mark(status: str | None) -> Text:
    if not status:
        return Text("")
    return Text(f" {status}", style=f"bold {DIFF_STYLE.get(status, '')}")


def state(value: str) -> Text:
    return plain(value, STATE_STYLE.get(value, ""))
