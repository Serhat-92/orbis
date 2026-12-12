"""T9: dış kaynaklı her değer düz metin olarak gösterilir.

Rich/Textual markup'ı yorumlanmaz (``Text`` nesnesi, markup yok), terminal kontrol karakterleri
ve kaçış dizileri ``sanitize_text`` ile atılır. Hedef kaynaklı bir başlık ``[bold]`` veya
``\\x1b[2J`` içerse bile ekranda yalnızca harfler görünür.
"""

from __future__ import annotations

from rich.text import Text

from orbis.security.sanitize import sanitize_text


def plain(value: object, style: str = "") -> Text:
    return Text(
        sanitize_text("" if value is None else str(value), keep_newlines=False), style=style
    )
