"""``?`` yardım ekranı: uygulamanın tüm kısayolları (spec 12.7: tamamen klavye ile kullanım)."""

from __future__ import annotations

from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import DataTable, Static

from orbis.i18n import _


class HelpScreen(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape,question_mark,q", "dismiss", _("Kapat")),
    ]
    DEFAULT_CSS = """
    HelpScreen { align: center middle; }
    HelpScreen > Vertical {
        width: 64; height: auto; max-height: 90%;
        border: round $accent; background: $surface; padding: 1 2;
    }
    HelpScreen DataTable { height: auto; }
    """

    def __init__(self, bindings: list[tuple[str, str]]) -> None:
        super().__init__()
        self.shortcuts = bindings

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(_("Kısayollar"), style="bold"))
            table: DataTable[Text] = DataTable(show_cursor=False, zebra_stripes=True)
            table.add_column(_("Tuş"))
            table.add_column(_("İşlem"))
            for key, description in self.shortcuts:
                table.add_row(Text(key, style="bold"), Text(description))
            yield table
            yield Static(Text(_("Esc veya ? ile kapatın."), style="dim"))
