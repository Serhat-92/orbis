"""Parser sözleşmesi ve kayıt defteri (spec 6.8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from orbis.core.exceptions import ParserNotFoundError
from orbis.core.models.enums import ParseStatus
from orbis.core.models.observation import Observation

MAX_INPUT_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class ParseContext:
    scan_id: str
    tool_version: str | None = None
    target_hint: tuple[str, ...] = ()


@dataclass
class ParseResult:
    observations: list[Observation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    status: ParseStatus = ParseStatus.OK
    tool_version: str | None = None


class Parser(Protocol):
    id: str  # "nmap_xml"
    version: int  # 1, 2, ...

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult: ...


def parser_ref(p: Parser) -> str:
    return f"{p.id}@{p.version}"


_REGISTRY: dict[str, Parser] = {}


def register(p: Parser) -> Parser:
    _REGISTRY[parser_ref(p)] = p
    return p


def get_parser(ref: str) -> Parser:
    if ref not in _REGISTRY:
        _load_builtin()
    try:
        return _REGISTRY[ref]
    except KeyError:
        raise ParserNotFoundError(f"Parser bulunamadı: {ref}") from None


def _load_builtin() -> None:
    # Kayıt yan etkisi için içe aktarım
    from orbis.parsers import (  # noqa: F401, PLC0415
        dnsx_jsonl,
        ffuf_json,
        gobuster_text,
        httpx_jsonl,
        httpx_jsonl_v2,
        nmap_xml,
        whatweb_json,
    )
