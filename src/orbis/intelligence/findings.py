"""Bulgu kuralları, parmak izi ve güven düzeyi (spec 7.6, 8.5).

Çekirdek araç setinde (Nmap, FFUF, WhatWeb, httpx, Gobuster, DNSx) hiçbir araç doğrudan bulgu
raporlamaz. Bulgular gözlemlerden, düzenlenebilir bir kural dosyasıyla türetilir
(``rules/findings.yaml``). Başlık, tür, önem derecesi ve açıklama **kural dosyasındadır**,
kodda değil: platform kendi önem derecesini uydurmaz; varsayılan ``info``.

Bulgu raporlayan araçlar (ör. Nuclei plugin'i) ``finding`` gözlemi üretir (``direct_match``):
tür, başlık ve önem derecesi aracın kendisinden gelir; parmak izi ve güven hesabı aynıdır.

Kurallar bildirimseldir (ADR-006): ``workflow/filters.py`` operatörleri, ``eval`` yok.

Saftır: veritabanı bilmez. Uygulama ``storage/repositories/findings.py`` içindedir.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from orbis.core.exceptions import OrbisError
from orbis.core.models.observation import OBS_ENDPOINT, OBS_FINDING, OBS_TECHNOLOGY
from orbis.i18n import _
from orbis.intelligence.correlation import WEB_SERVER_TECHNOLOGIES
from orbis.workflow.filters import matches, validate_where

RULES_FILE = Path(str(resources.files("orbis.rules") / "findings.yaml"))

SEVERITIES = ("info", "low", "medium", "high", "critical")
SIGNALS = ("direct", "indirect")
TENTATIVE, FIRM, CONFIRMED = "tentative", "firm", "confirmed"

OPEN, CONFIRMED_STATUS, RESOLVED = "open", "confirmed", "resolved"
FALSE_POSITIVE, ACCEPTED_RISK = "false_positive", "accepted_risk"
STATUSES = (OPEN, CONFIRMED_STATUS, RESOLVED, FALSE_POSITIVE, ACCEPTED_RISK)

# Durum makinesi (spec 7.6). Yeniden açma, yanlış bir kararın geri alınabilmesi içindir.
TRANSITIONS: dict[str, frozenset[str]] = {
    OPEN: frozenset({CONFIRMED_STATUS, FALSE_POSITIVE, ACCEPTED_RISK}),
    CONFIRMED_STATUS: frozenset({RESOLVED, FALSE_POSITIVE, ACCEPTED_RISK}),
    RESOLVED: frozenset({OPEN}),
    FALSE_POSITIVE: frozenset({OPEN}),
    ACCEPTED_RISK: frozenset({OPEN}),
}

# Kuralların seçebileceği alanlar (gözlem türüne göre)
FIELDS: dict[str, frozenset[str]] = {
    OBS_ENDPOINT: frozenset(
        {"url", "path", "segment", "basename", "status_code", "content_length", "title"}
    ),
    OBS_TECHNOLOGY: frozenset({"url", "name", "version", "category", "web_server"}),
}


class FindingRuleError(OrbisError):
    code = "E7004"


@dataclass(frozen=True)
class FindingRule:
    id: str
    type: str
    title: str
    severity: str
    signal: str
    observation: str
    where: Mapping[str, Any]
    description: str = ""


@dataclass(frozen=True)
class Match:
    rule: FindingRule
    location: str  # kanonik konum anahtarı

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.rule.type, self.location, self.rule.id)


def fingerprint(finding_type: str, location: str, source_id: str) -> str:
    """``sha256(tür | kanonik konum | kaynak tanımlayıcı)`` (spec 8.5)."""
    return hashlib.sha256(f"{finding_type}|{location}|{source_id}".encode()).hexdigest()


def load_rules(path: Path = RULES_FILE) -> list[FindingRule]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(data, list):
        raise FindingRuleError(_("{name}: kural listesi bekleniyordu").format(name=path.name))
    rules: list[FindingRule] = []
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, Mapping):
            raise FindingRuleError(_("{name}: her kural bir sözlük olmalı").format(name=path.name))
        rid = str(item.get("id", ""))
        if not rid or rid in seen:
            raise FindingRuleError(
                _("{name}: eksik veya tekrarlanan kural kimliği {rid!r}").format(
                    name=path.name, rid=rid
                )
            )
        seen.add(rid)
        when = item.get("when") or {}
        obs = when.get("observation")
        if obs not in FIELDS:
            raise FindingRuleError(
                _("{rid}: when.observation {v1} olmalı").format(rid=rid, v1=", ".join(FIELDS))
            )
        where = when.get("where") or {}
        validate_where(where, FIELDS[obs])
        severity = str(item.get("severity", "info"))
        if severity not in SEVERITIES:
            raise FindingRuleError(
                _("{rid}: önem derecesi {v1} olmalı").format(rid=rid, v1=", ".join(SEVERITIES))
            )
        signal = str(item.get("signal", "indirect"))
        if signal not in SIGNALS:
            raise FindingRuleError(_("{rid}: signal direct veya indirect olmalı").format(rid=rid))
        for key in ("type", "title"):
            if not item.get(key):
                raise FindingRuleError(_("{rid}: {key} zorunlu").format(rid=rid, key=key))
        rules.append(
            FindingRule(
                id=rid,
                type=str(item["type"]),
                title=str(item["title"]),
                severity=severity,
                signal=signal,
                observation=str(obs),
                where=where,
                description=str(item.get("description", "")).strip(),
            )
        )
    return rules


def endpoint_record(attributes: Mapping[str, Any]) -> dict[str, Any]:
    """Kuralların gördüğü endpoint alanları. ``segment``: ilk yol parçası, küçük harf."""
    path = str(attributes.get("path") or "/")
    parts = [p for p in path.split("/") if p]
    return {
        "url": attributes.get("url"),
        "path": path,
        "segment": parts[0].lower() if parts else "",
        "basename": parts[-1].lower() if parts else "",
        "status_code": attributes.get("status_code"),
        "content_length": attributes.get("content_length"),
        "title": attributes.get("title"),
    }


def technology_record(attributes: Mapping[str, Any]) -> dict[str, Any]:
    """``web_server``: kanonik ad bilinen bir web sunucusu ya da kategori ``web-server``."""
    record = {k: attributes.get(k) for k in ("url", "name", "version", "category")}
    record["web_server"] = (
        record["category"] == "web-server" or record["name"] in WEB_SERVER_TECHNOLOGIES
    )
    return record


def origin(url: str) -> str:
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}/"


def direct_match(attributes: Mapping[str, Any]) -> Match | None:
    """Aracın doğrudan raporladığı bulgu (``OBS_FINDING``): başlık, tür ve önem derecesi
    aracın kendisinden gelir (ör. Nuclei şablonu); platform uydurmaz. Eksik veya geçersiz
    nitelikli gözlem bulgu üretmez (gözlem kanıt olarak kalır)."""
    ftype, title, location = (str(attributes.get(k) or "") for k in ("type", "title", "location"))
    source = str(attributes.get("source_id") or ftype)
    severity = str(attributes.get("severity") or "info")
    signal = str(attributes.get("signal") or "indirect")
    if not (ftype and title and location) or severity not in SEVERITIES or signal not in SIGNALS:
        return None
    rule = FindingRule(
        id=source,
        type=ftype,
        title=title,
        severity=severity,
        signal=signal,
        observation=OBS_FINDING,
        where={},
        description=str(attributes.get("description") or "").strip(),
    )
    return Match(rule, location)


def evaluate(
    obs_type: str, attributes: Mapping[str, Any], rules: Iterable[FindingRule]
) -> list[Match]:
    if obs_type == OBS_FINDING:
        match = direct_match(attributes)
        return [match] if match is not None else []
    if obs_type == OBS_ENDPOINT:
        record = endpoint_record(attributes)
    elif obs_type == OBS_TECHNOLOGY:
        record = technology_record(attributes)
    else:
        return []
    url = str(record.get("url") or "")
    if not url:
        return []
    out: list[Match] = []
    for rule in rules:
        if rule.observation != obs_type or not matches(record, rule.where):
            continue
        # Teknoloji bulguları kaynağa (origin) ve teknolojiye bağlıdır, tek tek URL'lere değil
        location = f"{origin(url)}#{record['name']}" if obs_type == OBS_TECHNOLOGY else url
        out.append(Match(rule, location))
    return out


def confidence(signal: str, tools: set[str], status: str) -> str:
    """Spec 7.6: tek araç dolaylı → tentative; doğrudan veya iki bağımsız araç → firm;
    kullanıcı doğruladıysa → confirmed."""
    if status in (CONFIRMED_STATUS, RESOLVED):
        return CONFIRMED
    if signal == "direct" or len(tools) >= 2:
        return FIRM
    return TENTATIVE


def can_transition(old: str, new: str) -> bool:
    return new in TRANSITIONS.get(old, frozenset())
