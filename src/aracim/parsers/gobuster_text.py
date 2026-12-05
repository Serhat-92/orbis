"""``gobuster_text@1`` (text-fallback): Gobuster ``dir`` metin çıktısı.

Gobuster yerleşik JSON çıktısı sunmaz. Metin biçimi sürümler arasında değişir:
3.6 ``/admin (Status: 301) ...``, 3.8 ``admin (Status: 301) ...``. Tanınmayan
satırlar atlanır ve uyarı olarak raporlanır; sonuç ``text_fallback`` işaretlidir.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

from aracim.core.exceptions import InvalidTargetError
from aracim.core.models.enums import ParseStatus
from aracim.normalize import normalize_url
from aracim.parsers._web import MAX_LINE_BYTES, endpoint_observation
from aracim.parsers.base import MAX_INPUT_BYTES, ParseContext, ParseResult, register

_LINE = re.compile(
    r"^(?P<path>\S+)\s+\(Status:\s*(?P<status>\d{3})\)"
    r"(?:\s+\[Size:\s*(?P<size>\d+)\])?"
    r"(?:\s+\[-->\s*(?P<redirect>[^\]]+)\])?\s*$"
)
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class GobusterTextParser:
    id = "gobuster_text"
    version = 1
    ref = "gobuster_text@1"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        if not ctx.target_hint:
            result.status = ParseStatus.FAILED
            result.warnings.append("Temel URL bilinmiyor (target_hint boş).")
            return result
        try:
            base = normalize_url(ctx.target_hint[0]).key
            size = raw.stat().st_size
        except (InvalidTargetError, OSError) as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"Girdi hatası: {exc}")
            return result
        if size > MAX_INPUT_BYTES:
            result.status = ParseStatus.FAILED
            result.warnings.append("Ham dosya çok büyük.")
            return result
        if not base.endswith("/"):
            base += "/"

        skipped = 0
        with raw.open("rb") as fh:
            for lineno, line_b in enumerate(fh, start=1):
                if len(line_b) > MAX_LINE_BYTES:
                    skipped += 1
                    continue
                line = _ANSI.sub("", line_b.decode("utf-8", errors="replace")).strip()
                if not line:
                    continue
                m = _LINE.match(line)
                if not m:
                    skipped += 1
                    continue
                path = m.group("path").lstrip("/")
                url = base + quote(path, safe="/%._-~")
                try:
                    obs = endpoint_observation(
                        url,
                        self.ref,
                        f"line:{lineno}",
                        status=int(m.group("status")),
                        length=int(m.group("size")) if m.group("size") else None,
                        redirect=m.group("redirect"),
                        extra={"text_fallback": True},
                    )
                except InvalidTargetError:
                    skipped += 1
                    continue
                result.observations.append(obs)
        if skipped:
            result.warnings.append(f"Kayıt atlandı: {skipped} satır tanınmadı (text-fallback)")
            result.status = ParseStatus.PARTIAL
        return result


PARSER = register(GobusterTextParser())
