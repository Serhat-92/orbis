"""Terminal kontrol karakteri temizleme (T9).

Araç çıktıları hedefin kontrol ettiği veriyi taşır. Ekrana basılmadan önce
ANSI CSI/OSC/DCS dizileri ve diğer C0/C1 kontrol karakterleri kaldırılır.
"""

from __future__ import annotations

import re

# CSI | OSC | DCS/SOS/PM/APC | tek karakterli ESC dizileri
_ANSI = re.compile(
    r"""
    \x1b\[[0-?]*[ -/]*[@-~]            # CSI
  | \x1b\][^\x07\x1b]*(?:\x07|\x1b\\)? # OSC
  | \x1b[PX^_][^\x1b]*(?:\x1b\\)?      # DCS / SOS / PM / APC
  | \x1b[@-Z\\-_]                       # 2 karakterli ESC
  | \x9b[0-?]*[ -/]*[@-~]              # 8 bit CSI
  | \x9d[^\x07\x9c]*(?:\x07|\x9c)?     # 8 bit OSC
    """,
    re.VERBOSE,
)
# \t ve \n dışındaki C0, DEL ve C1 kontrol karakterleri
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Görsel yanıltma için kullanılabilen Unicode biçim karakterleri (bidi override vb.)
_BIDI = re.compile("[\\u200e\\u200f\\u202a-\\u202e\\u2066-\\u2069]")


def sanitize_text(value: str, *, keep_newlines: bool = True) -> str:
    out = _ANSI.sub("", value)
    out = _CTRL.sub("", out.replace("\r\n", "\n").replace("\r", "\n"))
    out = _BIDI.sub("", out)
    if not keep_newlines:
        out = out.replace("\n", " ")
    return out


def sanitize_bytes(data: bytes, *, keep_newlines: bool = True) -> str:
    """Geçersiz UTF-8 baytları güvenli biçimde (``U+FFFD``) gösterilir."""
    return sanitize_text(data.decode("utf-8", errors="replace"), keep_newlines=keep_newlines)
