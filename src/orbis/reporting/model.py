"""Ortak rapor veri modeli (spec 5.10; Faz 5). Markdown, HTML ve JSON aynı modelden üretilir.

Güvenlik sınırı burasıdır: modele giren her metin alanı **bir kez** temizlenir (terminal
kontrol karakterleri, T9) ve maskelenir (kimlik bilgileri, T6). Böylece hiçbir biçim
maskelemeyi unutamaz. Biçime özgü kaçışlama (Markdown sözdizimi, HTML) ise her
oluşturucunun işidir; model hedef kaynaklı metni olduğu gibi (ama temizlenmiş) taşır.

JSON çıktısı bu modelin kendisidir: ``schema_version`` alanı, şema
``docs/schemas/report-v1.json`` (``json_schema()`` ile üretilir, testte karşılaştırılır).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
