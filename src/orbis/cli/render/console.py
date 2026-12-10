"""Rich çıktı yardımcıları. Dış kaynaklı veri her zaman ``Text`` olarak (markup
yorumlanmadan) ve temizlenmiş biçimde basılır (T9)."""

from __future__ import annotations

import os

from rich.console import Console
from rich.text import Text

from orbis.core.exceptions import OrbisError
from orbis.security.sanitize import sanitize_text

console = Console(no_color=bool(os.environ.get("NO_COLOR")), highlight=False)
err_console = Console(stderr=True, no_color=bool(os.environ.get("NO_COLOR")), highlight=False)


def set_color(enabled: bool) -> None:
    """``--no-color``: modüller konsolları adla içe aktardığı için nesneler değiştirilmez."""
    for c in (console, err_console):
        c.no_color = not enabled


def set_quiet(enabled: bool) -> None:
    """``--quiet``: stdout'taki insan okunur çıktı susar; hatalar (stderr) ve ``--json`` kalır."""
    console.quiet = enabled


def safe(value: object, style: str | None = None) -> Text:
    """Güvenilmeyen veriyi markup'sız, kontrol karaktersiz Text'e çevirir."""
    return Text(
        sanitize_text("" if value is None else str(value), keep_newlines=False), style=style or ""
    )


def print_error(exc: OrbisError) -> None:
    t = Text()
    t.append(f"✖ {exc.code}  ", style="bold red")
    t.append(sanitize_text(exc.what), style="bold")
    if exc.why:
        t.append("\n  Neden:   ", style="dim")
        t.append(sanitize_text(exc.why))
    if exc.fix:
        t.append("\n  Çözüm:   ", style="dim")
        t.append(sanitize_text(exc.fix))
    t.append("\n  Ayrıntı: ", style="dim")
    t.append(f"orbis kb error {exc.code}")
    err_console.print(t)
