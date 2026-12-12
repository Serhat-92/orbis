"""orbis ile gelen workflow şablonları (spec 11.3, Ek D).

``orbis workflow run web-recon-basic -i target=…``: bir dosya yolu yerine şablon adı verilebilir.
Şablonlar diğer workflow dosyalarıyla aynı doğrulamadan geçer; ayrıcalıkları yoktur.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from orbis.core.exceptions import InputError
from orbis.i18n import _

_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def templates_dir() -> Path:
    return Path(str(resources.files(__name__)))


def template_names() -> list[str]:
    return sorted(p.stem for p in templates_dir().glob("*.yaml"))


def resolve_source(value: str) -> Path:
    """Var olan dosya yolu → o dosya; değilse şablon adı → paketteki şablon."""
    path = Path(value)
    if path.is_file():
        return path
    if _NAME.match(value):
        candidate = templates_dir() / f"{value}.yaml"
        if candidate.is_file():
            return candidate
    raise InputError(
        _("Workflow dosyası veya şablonu bulunamadı: {value}").format(value=value),
        fix=_("Şablonlar: ") + ", ".join(template_names()) + _("  ·  orbis workflow list"),
        code="E1010",
    )
