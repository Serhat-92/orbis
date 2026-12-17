"""HTML rapor (spec 5.10; Faz 5): tek dosya, satır içi CSS, JavaScript yok.

- Jinja2 ``autoescape=True``: hedef kaynaklı her metin (sayfa başlığı, banner, URL) metin
  olarak basılır; hiçbir zaman etiket veya öznitelik oluşturmaz (T8).
- Sıkı Content-Security-Policy meta etiketi: betik, harici stil, resim, yazı tipi, çerçeve,
  form hedefi yok; yalnızca satır içi stil. Sayfa hiçbir harici kaynak yüklemez.
- Bağlantı (``href``) yalnızca workspace içindeki kanıt dosyalarına, göreli yolla verilir;
  hedef kaynaklı URL'ler asla bağlantı olmaz (``javascript:`` vb. imkânsız).
- Renk tek başına bilgi taşımaz: önem derecesi, statü ve uyarılar sembol + metinle.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from datetime import date, datetime
from functools import cache
from importlib import resources
from typing import Any
from urllib.parse import quote

from jinja2 import Environment, StrictUndefined, Template

from orbis.reporting.model import ReportModel

TEMPLATE = resources.files("orbis.reporting") / "templates" / "report.html.j2"
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"

# Kanıt yolu orbis'in kendi ürettiği, workspace köküne göreli bir yoldur (scans/0004/raw.json).
# Yine de yalnızca bu dar biçime uyan yol bağlantı olur; gerisi düz metin.
_SAFE_REL = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_][A-Za-z0-9._/-]{0,255}$")

SEVERITY_MARK = {
    "critical": "◆◆",
    "high": "◆",
    "medium": "▲",
    "low": "▽",
    "info": "ℹ",
}
STATUS_MARK = {
    "NEW": "+",
    "NEW_FIRST_COVERAGE": "+",
    "CHANGED": "~",
    "REMOVED": "−",
    "UNVERIFIED": "?",
}


def fmt_value(value: object) -> object:
    """``finalize``: None → "—", zaman damgaları UTC. Kaçışlama autoescape'in işidir."""
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(value, date):
        return value.isoformat()
    return value


def evidence_href(path: str) -> str | None:
    """Rapor ``reports/`` altında; kanıt ``scans/…`` altında. Güvenli değilse bağlantı yok."""
    if not _SAFE_REL.match(path) or path.startswith("/"):
        return None
    return "../" + quote(path, safe="/._-")


@cache
def _template() -> Template:
    env = Environment(
        autoescape=True,
        finalize=fmt_value,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.globals.update(
        evidence_href=evidence_href,
        SEVERITY_MARK=SEVERITY_MARK,
        STATUS_MARK=STATUS_MARK,
        CSP=CSP,
    )
    return env.from_string(TEMPLATE.read_text(encoding="utf-8"))


def render(model: ReportModel) -> str:
    return _template().render({name: getattr(model, name) for name in type(model).model_fields})


def stream(fields: Mapping[str, Any]) -> Iterator[str]:
    """Aynı şablon, parça parça (büyük listeler tek geçişlik tembel dizilerdir)."""
    return _template().generate(dict(fields))
