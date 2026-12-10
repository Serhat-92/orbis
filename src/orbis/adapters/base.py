"""Adapter sözleşmesi (spec 6.6).

``build`` saf bir fonksiyondur: dosya sistemine yazmaz, ağa çıkmaz, süreç
başlatmaz. Böylece önizlenen argv ile çalıştırılan argv aynıdır.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from orbis.core.models.enums import Risk, TestType
from orbis.i18n import _


@dataclass(frozen=True)
class ScanRequest:
    """Kullanıcının veya workflow'un niyeti — araçtan bağımsız."""

    targets: tuple[str, ...]
    profile: str = "standard"  # fast | standard | deep | custom
    options: Mapping[str, object] = field(default_factory=dict)
    raw_args: tuple[str, ...] = ()  # yalnızca Advanced Mode


@dataclass(frozen=True)
class OutputFile:
    role: str  # "primary", "progress", "log"
    path: Path  # scan dizinine göreli
    parser: str | None  # "nmap_xml@1" vb.


@dataclass(frozen=True)
class CommandSpec:
    """Çalıştırılacak komutun tam ve değişmez tanımı."""

    tool_id: str
    argv: tuple[str, ...]  # shell'siz argüman listesi
    targets: tuple[str, ...]  # argv'ye giren kanonik hedefler (kapsam eşlemesi için)
    test_type: TestType
    outputs: tuple[OutputFile, ...]
    timeout_s: int
    risk: Risk
    requires_root: bool
    ports: str | None = None  # kapsam port kontrolü için açık port listesi
    raw_args: tuple[str, ...] = ()
    env_overrides: Mapping[str, str] = field(default_factory=dict)
    # IP sabitleme (R13): (sabitlenmiş köken, özgün köken), ör.
    # ("http://192.0.2.10:8080", "http://app.example.com:8080"). Gözlemler saklanmadan önce
    # özgün kökene çevrilir; böylece envanter ad üzerinden kalır.
    url_pins: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.argv, tuple) or not all(isinstance(a, str) for a in self.argv):
            raise TypeError(_("argv bir str tuple'ı olmalıdır"))
        if not self.argv:
            raise ValueError(_("argv boş olamaz"))


@dataclass(frozen=True)
class ParamExplanation:
    token: str
    summary: str
    kb_ref: str | None


@dataclass(frozen=True)
class PinPlan:
    """Web aracı için IP sabitleme kararı (spec 10.4, R13).

    ``request`` dolu: hedefler kapsam kontrolünde doğrulanan IP'ye çevrildi, ad ``Host``
    başlığı (ve https için SNI) olarak gönderilir. ``recheck`` dolu: sabitleme mümkün değil
    (SNI desteklemeyen araçta https, birden çok ad); süreç başlamadan hemen önce kapsam ve DNS
    yanıtı yeniden kontrol edilir, değişmişse tarama başlamaz.
    """

    request: ScanRequest | None = None
    url_pins: tuple[tuple[str, str], ...] = ()
    recheck: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class CoverageClaim:
    """Bu komut başarıyla biterse hangi kontrollerin yapılmış sayılacağı."""

    target: str
    check: str  # "tcp_ports", "web_paths" vb.
    domain: str  # "ports:1-1000", "wordlist:sha256:ab12…" vb.
    # Taramanın genel sonucundan farklıysa (ör. yanıt vermeyen host → "failed").
    result: str | None = None


@runtime_checkable
class Adapter(Protocol):
    id: str

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec: ...
    def explain(self, spec: CommandSpec) -> list[ParamExplanation]: ...
    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]: ...
