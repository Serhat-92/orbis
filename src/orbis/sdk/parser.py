"""SDK parser tabanı (spec 6.8).

Parser ham çıktı dosyasını **değişmez gözlemlere** çevirir; ağ, süreç ve yazma yoktur. Bozuk
satır/kayıt atlanır, uyarı eklenir ve durum ``PARTIAL`` olur; tümden okunamayan dosya
``FAILED`` döner. Her gözlem ham dosyadaki konumunu (``locator``) taşır (kanıt zinciri).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, ClassVar

from orbis.core.models.enums import ParseStatus
from orbis.core.models.observation import Observation
from orbis.parsers._web import iter_jsonl, load_json
from orbis.parsers.base import ParseContext, ParseResult


class BaseParser:
    id: ClassVar[str]  # "mytool_jsonl"
    version: ClassVar[int] = 1

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:  # pragma: no cover
        raise NotImplementedError

    # ------------------------------------------------------------------ yardımcılar
    def observation(
        self, type: str, subject_key: str, attributes: dict[str, Any], locator: str
    ) -> Observation:
        return Observation(
            type=type,
            subject_key=subject_key,
            attributes=attributes,
            locator=locator,
            parser_id=self.ref,
        )

    @staticmethod
    def jsonl(raw: Path, result: ParseResult) -> Iterator[tuple[int, Any]]:
        """JSONL satırları ``(satır_no, nesne)``; bozuk satır uyarı + ``PARTIAL``."""
        for line_no, obj, error in iter_jsonl(raw):
            if error is not None:
                result.warnings.append(f"satır {line_no}: {error}")
                result.status = ParseStatus.PARTIAL
                continue
            yield line_no, obj

    @staticmethod
    def json(raw: Path) -> Any:
        """Tek JSON belgesi (boyut sınırlı). Hata ``ValueError`` olarak yükselir."""
        return load_json(raw)
