"""Markdown rapor (spec 5.10, Ek E).

- Her keşif (endpoint) ham kanıt dosyasına, dosya içi konuma ve onu üreten
  taramaya (komut eki) referans verir.
- Tüm değişkenler varsayılan olarak kaçışlanır (Jinja2 ``finalize``): hedef
  kaynaklı metin (sayfa başlığı, banner) Markdown/HTML olarak yorumlanamaz (T8),
  terminal kontrol karakterleri temizlenir (T9), hassas değerler maskelenir (T6).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined

from orbis import __version__
from orbis.security.redaction import redact_argv, redact_text
from orbis.security.sanitize import sanitize_text

TEMPLATE = resources.files("orbis.reporting") / "templates" / "report.md.j2"
_MD_SPECIAL = str.maketrans(
    {
        "\\": "\\\\",
        "|": "\\|",
        "*": "\\*",
        "_": "\\_",
        "`": "\\`",
        "[": "\\[",
        "]": "\\]",
        "#": "\\#",
        "<": "&lt;",
        ">": "&gt;",
        "&": "&amp;",
    }
)


@dataclass(frozen=True)
class Code:
    """Satır içi kod olarak basılacak, yine de temizlenen/maskelenen metin."""

    text: str


@dataclass(frozen=True)
class Raw:
    """Şablonun kendi ürettiği güvenli Markdown (dış veri içermez)."""

    text: str


def md_escape(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, Raw):
        return value.text
    if isinstance(value, Code):
        text = redact_text(sanitize_text(value.text, keep_newlines=False))
        fence = "``" if "`" in text else "`"
        return f"{fence} {text} {fence}" if fence == "``" else f"`{text}`"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M UTC")
    text = redact_text(sanitize_text(str(value), keep_newlines=False))
    return text.translate(_MD_SPECIAL)


def shorten_paths(tokens: list[str], workspace_root: str | None = None) -> list[str]:
    """Workspace yolunu ``<workspace>``, ev dizinini ``~`` ile değiştirir.

    Rapor paylaşılabilir bir belgedir; kullanıcı adı ve dizin yapısı sızmamalı (T6).
    """
    home = str(Path.home())
    out = []
    for token in tokens:
        text = token.replace(workspace_root, "<workspace>") if workspace_root else token
        if len(home) > 1:
            text = text.replace(home + "/", "~/")
        out.append(text)
    return out


def shorten_command(tokens: list[str], workspace_root: str | None = None) -> str:
    """Yolları kısaltıp kabuk için alıntılar. ``~/`` tırnağın dışında kalır, böylece komut
    kopyalanıp yapıştırıldığında genişler."""
    import shlex  # noqa: PLC0415

    out = []
    for short in shorten_paths(tokens, workspace_root):
        if short.startswith("~/"):
            out.append("~/" + shlex.quote(short[2:]) if short[2:] else "~/")
        else:
            out.append(shlex.quote(short))
    return " ".join(out)


def command_code(argv: list[str], workspace_root: str | None = None) -> Code:
    """Komutu maskeleyerek ve yerel yolları kısaltarak basar."""
    return Code(shorten_command(redact_argv([str(a) for a in argv]), workspace_root))


def render(context: dict[str, Any]) -> str:
    env = Environment(
        # Markdown çıktısı: HTML autoescape yerine her değişken md_escape ile (finalize)
        # kaçışlanır; < > & dahil (T8). Bkz. tests/security/test_report.py
        autoescape=False,  # noqa: S701
        finalize=md_escape,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.globals.update(Code=Code, Raw=Raw, command_code=command_code)
    template = env.from_string(TEMPLATE.read_text(encoding="utf-8"))
    return template.render(version=__version__, **context)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
