"""Çelişen bilgiler ve kaynak güvenilirliği (spec 8.4).

Aynı nitelik için farklı araçlar farklı değer raporlayabilir (ör. Nmap ``Apache httpd``,
WhatWeb ``nginx``). Bu bir hata değil çoğu zaman bilgidir (ters vekil sunucu). Bu modül:

- her kaynağın **en son** iddiasını alır,
- değerleri nitelik türüne göre karşılaştırılabilir anahtara çevirir,
- birden fazla farklı anahtar varsa niteliği **çelişkili** işaretler,
- öncelikli değeri kullanıcı çözümü > güvenilirlik tablosu sırasıyla seçer; diğerleri
  "alternatif gözlem" olarak kalır. Hiçbir gözlem silinmez.

Saftır: veritabanı bilmez. İddialar ``storage/repositories/correlation.py`` içinde toplanır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

import yaml

from orbis.i18n import _
from orbis.normalize.technology import normalize_technology

RELIABILITY_FILE = Path(str(resources.files("orbis.rules") / "source_reliability.yaml"))
LATEST = "latest"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

TOOL_BY_PARSER = {
    "nmap_xml@1": "nmap",
    "whatweb_json@1": "whatweb",
    "httpx_jsonl@1": "httpx",
    "httpx_jsonl@2": "httpx",
    "ffuf_json@1": "ffuf",
    "gobuster_text@1": "gobuster",
    "dnsx_jsonl@1": "dnsx",
    "orbis-resolver@1": "orbis",
}

# Web sunucusu teknolojileri: servis ürünüyle karşılaştırılabilir (kanonik adlar)
WEB_SERVER_TECHNOLOGIES = frozenset(
    {
        "apache-httpd",
        "nginx",
        "openresty",
        "microsoft-iis",
        "microsoft-httpapi",
        "lighttpd",
        "caddy",
        "jetty",
        "apache-tomcat",
        "gunicorn",
        "werkzeug",
        "python-simplehttp",
        "litespeed",
        "envoy",
        "traefik",
        "haproxy",
        "cloudflare",
    }
)


def tool_of(parser_id: str) -> str:
    return TOOL_BY_PARSER.get(parser_id, parser_id.split("@", 1)[0])


def value_key(attribute: str, value: object) -> str:
    """Karşılaştırma anahtarı: ``Apache httpd`` ile ``apache2`` aynı üründür."""
    text = str(value).strip()
    if attribute.endswith(".product"):
        return normalize_technology(text)
    return text.lower()


@dataclass(frozen=True)
class Claim:
    attribute: str  # "service.product" vb.
    value: str  # gösterim değeri (ham)
    tool: str
    observation_id: str
    observed_at: datetime | None = None
    scan: str | None = None
    locator: str | None = None

    @property
    def key(self) -> str:
        return value_key(self.attribute, self.value)


@dataclass
class AttributeView:
    attribute: str
    primary: Claim | None
    alternatives: list[Claim] = field(default_factory=list)
    conflict: bool = False
    resolved_by_user: bool = False

    @property
    def short_name(self) -> str:
        return self.attribute.split(".", 1)[1]


def load_reliability(path: Path = RELIABILITY_FILE) -> dict[str, list[str] | str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: dict[str, list[str] | str] = {}
    for attr, rule in data.items():
        if rule == LATEST:
            out[str(attr)] = LATEST
        elif isinstance(rule, list) and all(isinstance(x, str) for x in rule):
            out[str(attr)] = [str(x) for x in rule]
        else:
            raise ValueError(
                _("Geçersiz güvenilirlik kuralı: {attr}: {rule!r}").format(attr=attr, rule=rule)
            )
    return out


def latest_per_tool(claims: list[Claim]) -> list[Claim]:
    best: dict[str, Claim] = {}
    for c in claims:
        cur = best.get(c.tool)
        if cur is None or (c.observed_at or _EPOCH) >= (cur.observed_at or _EPOCH):
            best[c.tool] = c
    return list(best.values())


def decide(
    attribute: str,
    claims: list[Claim],
    rule: list[str] | str | None,
    resolution: str | None = None,
) -> AttributeView:
    current = latest_per_tool([c for c in claims if c.value not in ("", "None")])
    if not current:
        return AttributeView(attribute, None)
    conflict = len({c.key for c in current}) > 1

    primary: Claim | None = None
    resolved = False
    if resolution is not None:
        want = value_key(attribute, resolution)
        primary = next((c for c in current if c.key == want), None)
        resolved = primary is not None
    if primary is None:
        if rule == LATEST or rule is None:
            primary = max(current, key=lambda c: c.observed_at or _EPOCH)
        else:
            order = {tool: i for i, tool in enumerate(rule)}
            primary = min(
                current,
                key=lambda c: (
                    order.get(c.tool, len(order)),
                    -(c.observed_at or _EPOCH).timestamp(),
                ),
            )
    alternatives = [c for c in current if c is not primary and c.key != primary.key]
    return AttributeView(attribute, primary, alternatives, conflict, resolved)


ATTRIBUTE_LABELS = {"state": "durum", "product": "ürün", "version": "sürüm"}


def describe(view: AttributeView) -> str:
    """Tek satırlık çelişki açıklaması (CLI ve rapor ortak kullanır)."""
    label = ATTRIBUTE_LABELS.get(view.short_name, view.short_name)
    if view.primary is None:
        return f"{label}: —"
    why = "kullanıcı çözümü" if view.resolved_by_user else "güvenilirlik tablosu"
    text = f'{label}: {view.primary.tool} "{view.primary.value}" (öncelikli · {why})'
    alts = [
        f'{c.tool} "{c.value}"' + (f" (#{c.scan})" if c.scan else "") for c in view.alternatives
    ]
    if alts:
        text += " · alternatif: " + ", ".join(alts)
    return text
