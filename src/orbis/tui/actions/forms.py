"""Form ve onay ekranları için ortak taban."""

from __future__ import annotations

from typing import Any, ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from orbis.i18n import _

BOX_CSS = """
{name} { align: center middle; }
{name} > Vertical {
    width: 90; max-width: 95%; height: auto; max-height: 90%;
    border: round $accent; background: $surface; padding: 1 2;
}
{name} .title { text-style: bold; margin-bottom: 1; }
{name} .hint { color: $text-muted; margin-top: 1; }
{name} .label { margin-top: 1; }
{name} Input, {name} Select { margin: 0; }
"""


def box_css(name: str) -> str:
    return BOX_CSS.replace("{name}", name)


class FormScreen[T](ModalScreen[T | None]):
    """``ctrl+s`` veya son alanda ``Enter`` → ``submit``; ``Esc`` → vazgeç (``None``)."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", _("Vazgeç")),
        Binding("ctrl+s", "submit", _("Gönder"), priority=True),
    ]
    TITLE = ""

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self.TITLE), classes="title")
            yield from self.fields()
            yield Static(Text(_("ctrl+s gönder · Esc vazgeç · Tab sonraki alan")), classes="hint")

    def fields(self) -> ComposeResult:  # pragma: no cover - alt sınıflar
        yield from ()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_submit()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_submit(self) -> None:  # pragma: no cover - alt sınıflar
        raise NotImplementedError

    def value(self, selector: str) -> str:
        widget: Any = self.query_one(selector)
        return str(widget.value or "").strip()
