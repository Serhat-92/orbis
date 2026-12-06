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

    def __post_init__(self) -> None:
        if not isinstance(self.argv, tuple) or not all(isinstance(a, str) for a in self.argv):
            raise TypeError("argv bir str tuple'ı olmalıdır")
        if not self.argv:
            raise ValueError("argv boş olamaz")


@dataclass(frozen=True)
class ParamExplanation:
    token: str
    summary: str
    kb_ref: str | None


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
