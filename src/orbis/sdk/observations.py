"""SDK gözlem kurucuları: ad (pasif keşif) ve aracın doğrudan raporladığı bulgu.

Kurucular girdiyi doğrular ve ``ValueError``/``InvalidTargetError`` yükseltir; parser bu
durumda kaydı atlamalı, uyarı eklemeli ve durumu ``PARTIAL`` yapmalıdır.
"""

from __future__ import annotations

from collections.abc import Sequence

from orbis.core.models.observation import OBS_FINDING, OBS_HOSTNAME, Observation
from orbis.intelligence.findings import SEVERITIES, SIGNALS
from orbis.normalize import normalize_hostname, normalize_ip
from orbis.parsers._web import clip

__all__ = ["SEVERITIES", "SIGNALS", "finding_observation", "hostname_observation"]


def hostname_observation(
    name: str,
    parser_id: str,
    locator: str,
    *,
    source: str | None = None,
    ip: str | None = None,
) -> Observation:
    """Keşfedilen bir ad. ``ip`` yoksa (pasif kaynaklar) envanterde yalnızca ad oluşur;
    kapsam kurallarınca tanımlı değilse **aday**dır, hiçbir taramanın girdisi olmaz."""
    canonical = normalize_hostname(name)
    attributes: dict[str, object] = {"source": clip(source, 64)} if source else {}
    if ip is not None:
        attributes["ip"] = normalize_ip(ip)
        attributes["record_type"] = "USER"
    return Observation(OBS_HOSTNAME, canonical, attributes, locator, parser_id)


def finding_observation(
    finding_type: str,
    title: str,
    location: str,
    parser_id: str,
    locator: str,
    *,
    severity: str = "info",
    signal: str = "indirect",
    source_id: str | None = None,
    url: str | None = None,
    description: str = "",
    references: Sequence[str] = (),
    tags: Sequence[str] = (),
) -> Observation:
    """Aracın kendisinin raporladığı bulgu (ör. bir şablon eşleşmesi).

    - ``finding_type``/``source_id``: parmak izi ``sha256(tür | konum | kaynak)``; aynı
      eşleşme tekrar raporlanınca yeni bulgu açılmaz.
    - ``severity`` aracın verdiği derece (``info`` … ``critical``); platform uydurmaz.
    - ``signal``: ``direct`` → araç koşulu doğrudan doğruladı (güven ``firm``);
      ``indirect`` → sezgi (tek araçla ``tentative``).
    - ``url`` verilirse bulgu envanterdeki uç noktaya/servise bağlanır.
    """
    if severity not in SEVERITIES:
        raise ValueError(f"severity {severity!r}: {', '.join(SEVERITIES)} olmalı")
    if signal not in SIGNALS:
        raise ValueError(f"signal {signal!r}: {', '.join(SIGNALS)} olmalı")
    if not (finding_type and title and location):
        raise ValueError("finding_type, title ve location zorunlu")
    attributes: dict[str, object] = {
        "type": clip(finding_type, 128),
        "title": clip(title, 256),
        "severity": severity,
        "signal": signal,
        "location": clip(location, 2048),
        "source_id": clip(source_id or finding_type, 256),
    }
    if url:
        attributes["url"] = url
    if description:
        attributes["description"] = clip(description, 4096)
    if references:
        attributes["references"] = [clip(r, 512) for r in list(references)[:20]]
    if tags:
        attributes["tags"] = [clip(t, 64) for t in list(tags)[:50]]
    return Observation(OBS_FINDING, str(attributes["location"]), attributes, locator, parser_id)
