"""``subfinder_jsonl@1``: Subfinder ``-oJ`` çıktısı → ad gözlemleri (IP'siz, pasif).

Kayıt biçimi: ``{"host": "...", "input": "...", "source": "..."}``; ``-cs`` ile
``"sources": [...]``. Girdi alanının altında olmayan adlar atlanır (uyarı + PARTIAL): pasif
kaynaklar ilgisiz kayıt döndürebilir ve bunlar envantere aday olarak bile girmemelidir.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from orbis.sdk import (
    BaseParser,
    InvalidTargetError,
    ParseContext,
    ParseResult,
    ParseStatus,
    hostname_observation,
    normalize_hostname,
)


def _sources(rec: dict[str, Any]) -> str | None:
    raw = rec.get("sources")
    if isinstance(raw, list):
        names = sorted({str(s) for s in raw if isinstance(s, str) and s})
        return ",".join(names) or None
    single = rec.get("source")
    return single if isinstance(single, str) and single else None


class SubfinderJsonlParser(BaseParser):
    id = "subfinder_jsonl"
    version = 1

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            records = list(self.jsonl(raw, result))
        except OSError as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"okunamadı: {exc}")
            return result
        seen: set[str] = set()
        for line_no, rec in records:
            loc = f"line:{line_no}"
            if not isinstance(rec, dict) or not isinstance(rec.get("host"), str):
                result.warnings.append(f"satır {line_no}: host yok")
                result.status = ParseStatus.PARTIAL
                continue
            try:
                name = normalize_hostname(rec["host"])
                root = normalize_hostname(str(rec.get("input") or ""))
            except InvalidTargetError:
                result.warnings.append(f"satır {line_no}: geçersiz ad")
                result.status = ParseStatus.PARTIAL
                continue
            if name != root and not name.endswith("." + root):
                result.warnings.append(f"satır {line_no}: {name} {root} altında değil; atlandı")
                result.status = ParseStatus.PARTIAL
                continue
            if name in seen:
                continue
            seen.add(name)
            result.observations.append(
                hostname_observation(name, self.ref, loc, source=_sources(rec))
            )
        return result
