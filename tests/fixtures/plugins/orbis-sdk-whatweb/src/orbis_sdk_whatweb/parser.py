"""``sdkweb_json@1``: WhatWeb ``--log-json`` dizisi → endpoint + teknoloji gözlemleri."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from orbis.sdk import (
    BaseParser,
    InvalidTargetError,
    ParseContext,
    ParseResult,
    ParseStatus,
    as_int,
    endpoint_observation,
    technology_observation,
)

# Teknoloji olmayan WhatWeb eklentileri (kısa liste; örnek amaçlı)
META = frozenset({"Title", "IP", "Country", "HTTPServer", "HTML5", "Script", "RedirectLocation"})


def _first(plugin: object, key: str) -> str | None:
    values = plugin.get(key) if isinstance(plugin, dict) else None
    return str(values[0]) if isinstance(values, list) and values else None


class SdkWebJsonParser(BaseParser):
    id = "sdkweb_json"
    version = 1

    def _records(self, raw: Path, result: ParseResult) -> list[Any]:
        try:
            data = self.json(raw)
            return data if isinstance(data, list) else [data]
        except ValueError:
            pass
        records = []
        for raw_line in raw.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip().rstrip(",")
            if line in ("", "[", "]"):
                continue
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
        result.status = ParseStatus.PARTIAL if records else ParseStatus.FAILED
        result.warnings.append("JSON dizisi eksik; kayıtlar tek tek kurtarıldı.")
        return records

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            records = self._records(raw, result)
        except OSError as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"okunamadı: {exc}")
            return result
        for i, rec in enumerate(records):
            loc = f"/{i}"
            if not isinstance(rec, dict) or not isinstance(rec.get("target"), str):
                result.warnings.append(f"Kayıt atlandı: {loc}")
                result.status = ParseStatus.PARTIAL
                continue
            plugins = rec.get("plugins") if isinstance(rec.get("plugins"), dict) else {}
            try:
                ep = endpoint_observation(
                    rec["target"],
                    self.ref,
                    loc,
                    status=as_int(rec.get("http_status")),
                    title=_first(plugins.get("Title"), "string"),
                )
            except InvalidTargetError:
                result.warnings.append(f"Kayıt atlandı: {loc} geçersiz url")
                result.status = ParseStatus.PARTIAL
                continue
            result.observations.append(ep)
            for name, plugin in sorted(plugins.items()):
                if name in META or name.lower().startswith("vulnerable"):
                    continue
                obs = technology_observation(
                    ep.attributes["url"],
                    name,
                    _first(plugin, "version"),
                    self.ref,
                    f"{loc}/plugins/{name}",
                )
                if obs is not None:
                    result.observations.append(obs)
        return result
