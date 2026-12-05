"""Sonraki adım öneri motoru — workflow v1 (spec 11.1, 11.9).

Bir tarama bittiğinde envanterdeki varlıklara bildirimsel kuralları uygular ve
çalıştırılabilecek sonraki adımları önerir. Hiçbir şeyi kendisi çalıştırmaz:
önerilen her adım normal önizleme → kapsam → onay akışından geçer.

Öneriler yalnızca:
- kurulu ve sağlıklı adaptörler için,
- kapsam içinde olan hedefler için (``in_scope``; adaylar hiçbir zaman),
- henüz kapsanmamış (coverage kaydı olmayan) kontroller için gösterilir.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from aracim.core.models.enums import TestType
from aracim.normalize import normalize_url
from aracim.storage.tables import Service
from aracim.workflow.filters import FilterError, matches, validate_where

SERVICE_FIELDS = frozenset({"name", "port", "state", "transport", "tunnel", "product", "version"})
HTTPS_NAMES = frozenset({"https", "https-alt", "ssl/http", "ssl/https"})
RULES_FILE = Path(str(resources.files("aracim.rules") / "suggestions.yaml"))


class SuggestStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adapter: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    profile: str = "standard"
    reason: str
    skip_if_covered: str | None = None
    only_if_missing: str | None = None


class When(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: Literal["service"]
    where: dict[str, dict[str, Any]]

    @field_validator("where")
    @classmethod
    def _valid(cls, v: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        try:
            validate_where(v, SERVICE_FIELDS)
        except FilterError as exc:
            raise ValueError(exc.what) from exc
        return v


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    when: When
    suggest: list[SuggestStep]


def load_rules(path: Path = RULES_FILE) -> list[Rule]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [Rule.model_validate(r) for r in data]


@dataclass(frozen=True)
class Suggestion:
    number: int
    adapter: str
    profile: str
    target: str
    reason: str
    rule_id: str
    service: str  # "192.0.2.10:tcp/80"


def service_url(svc: Service, host: str) -> str:
    https = (
        svc.tunnel == "ssl"
        or (svc.name or "") in HTTPS_NAMES
        or (svc.port in (443, 8443) and (svc.name or "") not in ("http", "http-alt"))
    )
    scheme = "https" if https else "http"
    netloc = f"[{host}]" if ":" in host else host
    return normalize_url(f"{scheme}://{netloc}:{svc.port}/").key


def service_record(svc: Service) -> dict[str, Any]:
    return {f: getattr(svc, f) for f in SERVICE_FIELDS}


def suggest(
    services: Iterable[Service],
    *,
    available: set[str],
    in_scope: Callable[[str, TestType], bool],
    covered: Mapping[str, set[str]],
    rules: list[Rule] | None = None,
) -> list[Suggestion]:
    """``covered``: hedef URL → bu hedefte tamamlanmış kontrol adları."""
    rules = rules if rules is not None else load_rules()
    out: list[Suggestion] = []
    seen: set[tuple[str, str]] = set()
    for svc in sorted(services, key=lambda s: (s.host.ip, s.port)):
        if svc.host.scope_status != "in_scope":
            continue
        record = service_record(svc)
        for rule in rules:
            if not matches(record, rule.when.where):
                continue
            target = service_url(svc, svc.host.ip)
            if not in_scope(target, TestType.ACTIVE_WEB):
                continue
            for step in rule.suggest:
                if step.adapter not in available:
                    continue
                if step.only_if_missing and step.only_if_missing in available:
                    continue
                if step.skip_if_covered and step.skip_if_covered in covered.get(target, set()):
                    continue
                key = (step.adapter, target)
                if key in seen:
                    continue
                seen.add(key)
                out.append(
                    Suggestion(
                        number=len(out) + 1,
                        adapter=step.adapter,
                        profile=step.profile,
                        target=target,
                        reason=step.reason,
                        rule_id=rule.id,
                        service=f"{svc.host.ip}:{svc.transport}/{svc.port}",
                    )
                )
    return out
