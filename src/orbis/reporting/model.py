"""Ortak rapor veri modeli (spec 5.10; Faz 5). Markdown, HTML ve JSON aynı modelden üretilir.

Güvenlik sınırı burasıdır: modele giren her metin alanı **bir kez** temizlenir (terminal
kontrol karakterleri, T9) ve maskelenir (kimlik bilgileri, T6). Böylece hiçbir biçim
maskelemeyi unutamaz. Biçime özgü kaçışlama (Markdown sözdizimi, HTML) ise her
oluşturucunun işidir; model hedef kaynaklı metni olduğu gibi (ama temizlenmiş) taşır.

JSON çıktısı bu modelin kendisidir: ``schema_version`` alanı, şema
``docs/schemas/report-v1.json`` (``json_schema()`` ile üretilir, testte karşılaştırılır).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, date, datetime
from functools import cache
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

from orbis.security.redaction import redact_text
from orbis.security.sanitize import sanitize_text

SCHEMA_VERSION: Literal["1.0"] = "1.0"
SCHEMA_ID = "https://orbis.invalid/schemas/report-v1.json"  # tanımlayıcı; asla yüklenmez

Stale = Literal["REMOVED", "UNVERIFIED"]


def clean(value: str) -> str:
    """Rapora giren her metin: kontrol karakterleri ve satır sonları atılır, sırlar maskelenir.
    İdempotenttir (iki kez uygulamak sonucu değiştirmez)."""
    return redact_text(sanitize_text(value, keep_newlines=False))


def _clean_any(value: Any) -> Any:
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, datetime) and value.tzinfo is None:
        # SQLite saat dilimini saklamaz; okunan zaman damgaları UTC'dir. Açık UTC ile tüm
        # zaman damgaları aynı biçimde (``…Z``) yazılır; önceden yalnızca generated_at öyleydi.
        return value.replace(tzinfo=UTC)
    if isinstance(value, list | tuple):
        return [_clean_any(v) for v in value]
    return value


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("*", mode="before")
    @classmethod
    def _clean(cls, value: Any) -> Any:
        return _clean_any(value)


class ScopeRuleRef(_Model):
    id: str
    value: str


class Authorization(_Model):
    reference: str
    valid_until: date | None = None


class Summary(_Model):
    hosts: int
    services: int
    endpoints: int
    technologies: int
    scans: int
    findings: str = Field(description="İnsan okunur bulgu özeti, ör. '2 (1 medium, 1 info)'")
    findings_by_severity: dict[str, int]
    changes: str | None = Field(description="Önceki çalışmaya göre değişiklik özeti")


class Endpoint(_Model):
    url: str
    stale: Stale | None = Field(None, description="Son çalışmada REMOVED/UNVERIFIED ise")
    status_code: int | None = None
    content_length: int | None = None
    title: str | None = Field(None, description="Hedef kaynaklı; güvenilmez metin")
    technologies: str | None = None


class Service(_Model):
    transport: str
    port: int
    name: str
    product_version: str | None = Field(None, description="Hedef kaynaklı banner bilgisi")
    sources: str
    first_seen: datetime | None = None
    stale: Stale | None = None
    endpoints: list[Endpoint]
    conflicts: list[str] = Field(description="Kaynaklar arası çelişkiler (ör. farklı sürüm)")


class Host(_Model):
    ip: str
    hostnames: list[str]
    scope_status: str
    merged_into: str | None = None
    aliases: list[str]
    services: list[Service]


class EvidenceRef(_Model):
    """Bir bilginin ham kanıtı: workspace köküne göreli dosya, dosya içi konum, komut."""

    tool: str
    scan: str
    path: str
    sha256: str | None = None
    locator: str | None = None
    command: str | None = Field(None, description="Maskelenmiş, yolları kısaltılmış komut")


class Discovery(_Model):
    id: str
    url: str
    status_code: int | None = None
    redirect_to: str | None = None
    parser: str
    evidence: EvidenceRef


class Finding(_Model):
    id: str
    severity: str
    title: str
    location: str
    confidence: str
    status: str
    note: str | None = None
    description: str | None = None
    evidence: list[EvidenceRef]


class ChangeEntry(_Model):
    status: str
    entity: str
    detail: str | None = None


class Changes(_Model):
    old: str
    new: str
    summary: str
    entries: list[ChangeEntry] = Field(description="UNCHANGED satırlar dahil edilmez")


class ScanItem(_Model):
    short_id: str
    created_at: datetime
    tool: str
    command: str | None = None
    state: str
    parse_status: str


class EvidenceFile(_Model):
    path: str = Field(description="Workspace köküne göreli")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int
    media_type: str
    role: str
    scan: str


class WorkflowTask(_Model):
    task: str
    status: str
    attempts: int
    scan: str | None = None
    reason: str


class WorkflowSummary(_Model):
    run: str
    workflow: str
    tasks: list[WorkflowTask]


class ReportModel(_Model):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    workspace: str
    generated_at: datetime
    platform_version: str
    scope_includes: list[ScopeRuleRef]
    scope_excludes: list[ScopeRuleRef]
    authorization: Authorization | None = None
    summary: Summary
    workflow: WorkflowSummary | None = None
    hosts: list[Host]
    orphan_endpoints: list[Endpoint]
    findings: list[Finding]
    changes: Changes | None = None
    discoveries: list[Discovery]
    scans: list[ScanItem]
    evidence_files: list[EvidenceFile]


def json_schema() -> dict[str, Any]:
    schema = ReportModel.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SCHEMA_ID,
        **schema,
    }


class Lazy[T]:
    """Tek geçişlik tembel liste (akışlı rapor, Faz 7 dal 6): öğeler yazılırken üretilir ve
    doğrulanır, belleğe toplanmaz. ``bool`` ve ``len`` önceden bilinen sayıdan gelir
    (şablonlardaki ``{% if liste %}`` için)."""

    def __init__(self, count: int, factory: Callable[[], Iterator[T]]) -> None:
        self.count = count
        self._factory = factory

    def __bool__(self) -> bool:
        return self.count > 0

    def __len__(self) -> int:
        return self.count

    def __iter__(self) -> Iterator[T]:
        return self._factory()


def stream_json(fields: Mapping[str, Any]) -> Iterator[str]:
    """``ReportModel(**fields).model_dump_json(indent=2) + "\\n"`` ile bayt bayt aynı çıktı,
    parça parça. Büyük listeler (``Lazy``) öğe öğe yazılır; diğer alanlar alan türüyle
    doğrulanıp yazılır (model düzeyindeki temizleme ``_clean_any`` önce uygulanır)."""
    names = list(ReportModel.model_fields)
    yield "{\n"
    for i, name in enumerate(names):
        info = ReportModel.model_fields[name]
        sep = "," if i < len(names) - 1 else ""
        key = json.dumps(name)
        value = fields[name] if name in fields else info.get_default()
        if isinstance(value, Lazy):
            it = iter(value)
            item = next(it, None)
            if item is None:
                yield f"  {key}: []{sep}\n"
                continue
            yield f"  {key}: [\n"
            while item is not None:
                nxt = next(it, None)
                body = _ITEM_INDENT.sub("\n    ", item.model_dump_json(indent=2))
                yield f"    {body}{',' if nxt is not None else ''}\n"
                item = nxt
            yield f"  ]{sep}\n"
            continue
        adapter = _adapter(name)
        validated = adapter.validate_python(_clean_any(value))
        body = _ITEM_INDENT.sub("\n  ", adapter.dump_json(validated, indent=2).decode())
        yield f"  {key}: {body}{sep}\n"
    yield "}\n"


_ITEM_INDENT = re.compile(r"\n")


def validated_fields(fields: Mapping[str, Any]) -> dict[str, Any]:
    """Şablonlar için alanlar: ``Lazy`` olmayanlar ``ReportModel`` alanı gibi temizlenip
    doğrulanır (model düzeyindeki temizleme dahil); ``Lazy`` öğeleri zaten doğrulanmış modeldir."""
    out: dict[str, Any] = {}
    for name, info in ReportModel.model_fields.items():
        value = fields[name] if name in fields else info.get_default()
        out[name] = (
            value if isinstance(value, Lazy) else _adapter(name).validate_python(_clean_any(value))
        )
    return out


@cache
def _adapter(name: str) -> TypeAdapter[Any]:
    annotation = ReportModel.model_fields[name].annotation
    assert annotation is not None  # noqa: S101 — tüm alanlar açıklamalı
    return TypeAdapter(annotation)
