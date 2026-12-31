"""İnsan okunur zaman: CLI ve TUI aynı biçimi ve aynı yerel saat dilimini kullanır.

``--json`` çıktısı ve raporlar bunu kullanmaz; orada zaman damgaları açık UTC'dir.
"""

from __future__ import annotations

from datetime import UTC, datetime


def when(value: datetime | None) -> str:
    """Yerel saat, dakikaya kadar. SQLite saat dilimini saklamaz; dilimsiz değer UTC'dir."""
    if value is None:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone().strftime("%Y-%m-%d %H:%M")
