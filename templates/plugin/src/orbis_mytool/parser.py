"""``mytool_jsonl@1``: mytool JSONL çıktısı → endpoint + teknoloji gözlemleri.

Kurallar: ağ, süreç ve yazma yok; bozuk satır atlanır (uyarı + PARTIAL); her gözlem ham
dosyadaki konumunu (``locator``) taşır. Çıktı biçimi değişirse ``version`` artırılır.
"""

from __future__ import annotations

from pathlib import Path

from orbis.sdk import (
    BaseParser,
    InvalidTargetError,
    ParseContext,
    ParseResult,
    ParseStatus,
    as_int,
    clip,
    endpoint_observation,
    technology_observation,
)


class MytoolJsonlParser(BaseParser):
    id = "mytool_jsonl"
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
            if not isinstance(rec, dict) or not isinstance(rec.get("url"), str):
                result.warnings.append(f"satır {line_no}: url yok")
                result.status = ParseStatus.PARTIAL
                continue
            if result.tool_version is None and isinstance(rec.get("version"), str):
                result.tool_version = rec["version"]
            try:
                ep = endpoint_observation(
                    rec["url"],
                    self.ref,
                    loc,
                    status=as_int(rec.get("status_code")),
                    title=clip(rec.get("title")),
                )
            except InvalidTargetError:
                result.warnings.append(f"satır {line_no}: geçersiz url")
                result.status = ParseStatus.PARTIAL
                continue
            result.observations.append(ep)
            techs = rec.get("tech")
            for i, tech in enumerate(techs if isinstance(techs, list) else []):
                if not isinstance(tech, dict) or not isinstance(tech.get("name"), str):
                    continue
                version = tech.get("version")
                obs = technology_observation(
                    ep.attributes["url"],
                    tech["name"],
                    version if isinstance(version, str) else None,
                    self.ref,
                    f"{loc}/tech/{i}",
                )
                if obs is not None:
                    result.observations.append(obs)
        return result
