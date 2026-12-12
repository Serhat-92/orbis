"""Rich çıktı yardımcıları. Dış kaynaklı veri her zaman ``Text`` olarak (markup
yorumlanmadan) ve temizlenmiş biçimde basılır (T9)."""

from __future__ import annotations

import os
import re

from rich.console import Console
from rich.text import Text

from orbis.core.exceptions import OrbisError
from orbis.i18n import _, language
from orbis.security.sanitize import sanitize_text

console = Console(no_color=bool(os.environ.get("NO_COLOR")), highlight=False)
err_console = Console(stderr=True, no_color=bool(os.environ.get("NO_COLOR")), highlight=False)


_TURKISH = re.compile("[çğıöşüÇĞİÖŞÜ]")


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
    """Hata kodu + ne oldu / neden / çözüm (spec 12.5). İletiler çağrı yerinde ``_()`` ile
    çevrilir; çevrilmemiş bir ileti kalırsa İngilizce arayüzde kodun KB başlığı da gösterilir."""
    t = Text()
    t.append(f"✖ {exc.code}  ", style="bold red")
    if language() != "tr" and _TURKISH.search(exc.what):
        # Henüz işaretlenmemiş (Türkçe kalmış) bir ileti: en azından kodun İngilizce başlığı
        from orbis.knowledge.service import KnowledgeService  # noqa: PLC0415

        entry = KnowledgeService().error(exc.code)
        if entry is not None:
            t.append(f"{entry.title}: ", style="bold")
    t.append(sanitize_text(exc.what), style="bold")
    if exc.why:
        t.append("\n  " + _("Neden:") + "   ", style="dim")
        t.append(sanitize_text(exc.why))
    if exc.fix:
        t.append("\n  " + _("Çözüm:") + "   ", style="dim")
        t.append(sanitize_text(exc.fix))
    t.append("\n  " + _("Ayrıntı:") + " ", style="dim")
    t.append(_("orbis kb error {code}").format(code=exc.code))
    err_console.print(t)
