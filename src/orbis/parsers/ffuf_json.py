"""``ffuf_json@1``: FFUF ``-of json`` çıktısı → endpoint gözlemleri."""

from __future__ import annotations

import json
from pathlib import Path

from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.enums import ParseStatus
from orbis.parsers._web import as_int, endpoint_observation, load_json
from orbis.parsers.base import ParseContext, ParseResult, register

RATE_LIMITED = 429


class FfufJsonParser:
    id = "ffuf_json"
    version = 1
    ref = "ffuf_json@1"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            data = load_json(raw)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"FFUF JSON okunamadı: {exc}")
            return result
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            result.status = ParseStatus.FAILED
            result.warnings.append("Beklenmeyen FFUF JSON yapısı ('results' yok).")
            return result
        config = data.get("config") if isinstance(data.get("config"), dict) else {}
        result.tool_version = None
        for i, item in enumerate(data["results"]):
            loc = f"/results/{i}"
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                result.warnings.append(f"Kayıt atlandı: {loc} url yok")
                continue
            if as_int(item.get("status")) == RATE_LIMITED:
                # Hız sınırı bir yanıt değil, yanıt alınamadığının işaretidir: endpoint sayılmaz.
                # Taramanın coverage'ı adaptörde (assess_coverage) kısmi işaretlenir (R5).
                result.warnings.append(f"Hız sınırı: {loc} 429 (endpoint sayılmadı)")
                continue
            try:
                obs = endpoint_observation(
                    item["url"],
                    self.ref,
                    loc,
                    status=as_int(item.get("status")),
                    length=as_int(item.get("length")),
                    redirect=item.get("redirectlocation") or None,
                    content_type=item.get("content-type"),
                    extra={
                        "words": as_int(item.get("words")),
                        "lines": as_int(item.get("lines")),
                        "fuzz_input": (item.get("input") or {}).get("FUZZ")
                        if isinstance(item.get("input"), dict)
                        else None,
                    },
                )
            except InvalidTargetError:
                result.warnings.append(f"Kayıt atlandı: {loc} geçersiz url")
                continue
            result.observations.append(obs)
        if config and config.get("url") is None:
            result.warnings.append("config.url yok")
        if any(w.startswith("Kayıt atlandı") for w in result.warnings):
            result.status = ParseStatus.PARTIAL
        return result


PARSER = register(FfufJsonParser())
