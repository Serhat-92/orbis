"""``httpx_jsonl@1``: ProjectDiscovery httpx ``-json`` (JSONL) çıktısı.

Alan adları sürümler arasında değişmiştir (``status-code`` → ``status_code``);
her ikisi de kabul edilir. Akışlı okunur; bozuk satır tüm dosyayı durdurmaz.
"""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any

from aracim.core.exceptions import InvalidTargetError
from aracim.core.models.enums import ParseStatus
from aracim.normalize.technology import split_server_header
from aracim.parsers._web import as_int, endpoint_observation, iter_jsonl, technology_observation
from aracim.parsers.base import MAX_INPUT_BYTES, ParseContext, ParseResult, register


def _get(rec: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in rec and rec[k] not in (None, ""):
            return rec[k]
    return None


def _ip(rec: dict[str, Any]) -> str | None:
    for cand in (rec.get("host"), *(rec.get("a") or [])):
        if isinstance(cand, str):
            try:
                return str(ipaddress.ip_address(cand))
            except ValueError:
                continue
    return None


class HttpxJsonlParser:
    id = "httpx_jsonl"
    version = 1
    ref = "httpx_jsonl@1"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            if raw.stat().st_size > MAX_INPUT_BYTES:
                raise ValueError("dosya çok büyük")
        except (OSError, ValueError) as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"httpx çıktısı okunamadı: {exc}")
            return result

        bad = 0
        for lineno, rec, err in iter_jsonl(raw):
            loc = f"line:{lineno}"
            if err is not None or not isinstance(rec, dict):
                bad += 1
                continue
            if rec.get("failed") is True:
                continue
            url = _get(rec, "url", "final_url")
            if not isinstance(url, str):
                bad += 1
                continue
            try:
                ep = endpoint_observation(
                    url,
                    self.ref,
                    loc,
                    status=as_int(_get(rec, "status_code", "status-code")),
                    length=as_int(_get(rec, "content_length", "content-length")),
                    title=_get(rec, "title"),
                    redirect=_get(rec, "location"),
                    content_type=_get(rec, "content_type", "content-type"),
                    ip=_ip(rec),
                    extra={"webserver": _get(rec, "webserver")},
                )
            except InvalidTargetError:
                bad += 1
                continue
            result.observations.append(ep)
            url_key = ep.attributes["url"]
            seen: set[str] = set()
            techs = rec.get("tech") or rec.get("technologies") or []
            for j, entry in enumerate(techs if isinstance(techs, list) else []):
                if not isinstance(entry, str):
                    continue
                name, _, ver = entry.partition(":")
                obs = technology_observation(
                    url_key, name, ver or None, self.ref, f"{loc}/tech/{j}"
                )
                if obs and obs.attributes["name"] not in seen:
                    seen.add(obs.attributes["name"])
                    result.observations.append(obs)
            server = _get(rec, "webserver")
            if isinstance(server, str):
                sname, sver = split_server_header(server)
                obs = technology_observation(
                    url_key, sname, sver, self.ref, f"{loc}/webserver", category="web-server"
                )
                if obs and obs.attributes["name"] not in seen:
                    result.observations.append(obs)
        if bad:
            result.warnings.append(f"Kayıt atlandı: {bad} satır ayrıştırılamadı")
            result.status = ParseStatus.PARTIAL if result.observations else ParseStatus.FAILED
        return result


PARSER = register(HttpxJsonlParser())
