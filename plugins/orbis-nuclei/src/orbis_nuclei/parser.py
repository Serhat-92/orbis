"""``nuclei_jsonl@1``: Nuclei ``-jsonl`` çıktısı → bulgu, uç nokta ve teknoloji gözlemleri.

Her eşleşme bir **bulgu** olur: tür ``nuclei:<template-id>``, başlık şablon adı, önem derecesi
şablonun kendi derecesi (platform uydurmaz; ``unknown`` → ``info``). Eşleşen URL bir uç nokta
gözlemi olur. ``tech`` etiketli şablonların eşleştirici adı teknoloji olarak kaydedilir.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from orbis.sdk import (
    SEVERITIES,
    BaseParser,
    InvalidTargetError,
    ParseContext,
    ParseResult,
    ParseStatus,
    clip,
    endpoint_observation,
    finding_observation,
    technology_observation,
)


def _str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if isinstance(v, (str, int, float))]
    if isinstance(value, str) and value:
        return [v.strip() for v in value.split(",") if v.strip()]
    return []


class NucleiJsonlParser(BaseParser):
    id = "nuclei_jsonl"
    version = 1

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            records = list(self.jsonl(raw, result))
        except OSError as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"okunamadı: {exc}")
            return result
        for line_no, rec in records:
            loc = f"line:{line_no}"
            try:
                self._record(rec, loc, result)
            except (InvalidTargetError, ValueError, TypeError) as exc:
                result.warnings.append(f"satır {line_no}: {exc}")
                result.status = ParseStatus.PARTIAL
        return result

    def _record(self, rec: Any, loc: str, result: ParseResult) -> None:
        if not isinstance(rec, dict):
            raise ValueError("kayıt bir nesne değil")
        template = rec.get("template-id")
        matched = rec.get("matched-at")
        info = rec.get("info") if isinstance(rec.get("info"), dict) else {}
        if not isinstance(template, str) or not template or not isinstance(matched, str):
            raise ValueError("template-id veya matched-at yok")
        severity = str(info.get("severity") or "info").lower()
        if severity not in SEVERITIES:
            severity = "info"
        matcher = rec.get("matcher-name")
        matcher = matcher if isinstance(matcher, str) and matcher else None
        tags = [t.lower() for t in _str_list(info.get("tags"))]
        url = matched if urlsplit(matched).scheme in ("http", "https") else None

        if url is not None:
            ep = endpoint_observation(url, self.ref, loc)
            result.observations.append(ep)
            url = ep.attributes["url"]
        title = str(info.get("name") or template)
        if matcher:
            title = f"{title} [{matcher}]"
        extracted = _str_list(rec.get("extracted-results"))
        description = str(info.get("description") or "").strip()
        if extracted:
            description = (description + "\n" if description else "") + (
                "Çıkarılan: " + ", ".join(clip(e, 200) or "" for e in extracted[:10])
            )
        result.observations.append(
            finding_observation(
                f"nuclei:{template}",
                title,
                url or matched,
                self.ref,
                loc,
                severity=severity,
                # Şablonun eşleştiricisi koşulu doğrudan sınadı (yanıt bu koşulu sağladı)
                signal="direct",
                source_id=f"{template}:{matcher}" if matcher else template,
                url=url,
                description=description,
                references=_str_list(info.get("reference")),
                tags=tags,
            )
        )
        if url is not None and "tech" in tags and matcher:
            version = extracted[0] if len(extracted) == 1 else None
            tech = technology_observation(url, matcher, version, self.ref, f"{loc}/matcher-name")
            if tech is not None:
                result.observations.append(tech)
