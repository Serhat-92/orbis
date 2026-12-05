"""``whatweb_json@1``: WhatWeb ``--log-json`` çıktısı → endpoint + teknoloji gözlemleri.

WhatWeb JSON'u bir dizi olarak yazar; yarıda kesilen çalıştırmalarda kapanış
``]`` eksik olabilir. Bu durumda kayıt kayıt kurtarma denenir (PARTIAL).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aracim.core.exceptions import InvalidTargetError
from aracim.core.models.enums import ParseStatus
from aracim.normalize.technology import split_server_header
from aracim.parsers._web import (
    MAX_JSON_BYTES,
    as_int,
    endpoint_observation,
    technology_observation,
)
from aracim.parsers.base import ParseContext, ParseResult, register

# Teknoloji olmayan (meta) WhatWeb eklentileri
META_PLUGINS = frozenset(
    {
        "Title",
        "IP",
        "Country",
        "UncommonHeaders",
        "RedirectLocation",
        "HTML5",
        "Script",
        "Frame",
        "Email",
        "Cookies",
        "HttpOnly",
        "X-Frame-Options",
        "Strict-Transport-Security",
        "X-XSS-Protection",
        "Meta-Refresh-Redirect",
        "PasswordField",
        "Object",
        "Via-Proxy",
        "Meta-Author",
        "X-UA-Compatible",
        "HTTPServer",
        "Content-Language",
        "Access-Control-Allow-Methods",
        "Allow",
        "Open-Graph-Protocol",
        "MetaGenerator",
        "X-Powered-By",
        "Google-Analytics",
        "X-Content-Type-Options",
        "Content-Security-Policy",
        "Referrer-Policy",
        "Permissions-Policy",
        "Access-Control-Allow-Origin",
    }
)


def _is_technology(name: str) -> bool:
    """Meta eklentiler ve zafiyet sezgileri (ör. Vulnerable-To-XSS) teknoloji değildir."""
    return name not in META_PLUGINS and not name.lower().startswith("vulnerable")


def _first(plugin: dict[str, Any], key: str) -> str | None:
    values = plugin.get(key)
    if isinstance(values, list) and values:
        return str(values[0])
    return None


def _load_records(raw: Path) -> tuple[list[Any], bool]:
    """(kayıtlar, kurtarıldı_mı)"""
    text = raw.read_text(encoding="utf-8", errors="replace")
    stripped = text.strip()
    if not stripped:
        return [], False
    try:
        data = json.loads(stripped)
        return (data if isinstance(data, list) else [data]), False
    except json.JSONDecodeError:
        pass
    records: list[Any] = []
    for raw_line in stripped.splitlines():
        line = raw_line.strip().rstrip(",")
        if line in ("[", "]", ""):
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records, True


class WhatWebJsonParser:
    id = "whatweb_json"
    version = 1
    ref = "whatweb_json@1"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            if raw.stat().st_size > MAX_JSON_BYTES:
                raise ValueError("dosya çok büyük")
            records, recovered = _load_records(raw)
        except (OSError, ValueError) as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"WhatWeb JSON okunamadı: {exc}")
            return result
        if recovered:
            if not records:
                result.status = ParseStatus.FAILED
                result.warnings.append("WhatWeb JSON ayrıştırılamadı.")
                return result
            result.warnings.append("JSON dizisi eksik; kayıtlar tek tek kurtarıldı.")
            result.status = ParseStatus.PARTIAL

        for i, rec in enumerate(records):
            loc = f"/{i}"
            if not isinstance(rec, dict) or not isinstance(rec.get("target"), str):
                result.warnings.append(f"Kayıt atlandı: {loc} target yok")
                result.status = ParseStatus.PARTIAL
                continue
            raw_plugins = rec.get("plugins")
            plugins: dict[str, Any] = raw_plugins if isinstance(raw_plugins, dict) else {}
            title = _first(plugins.get("Title", {}), "string")
            ip = _first(plugins.get("IP", {}), "string")
            redirect = _first(plugins.get("RedirectLocation", {}), "string")
            try:
                ep = endpoint_observation(
                    rec["target"],
                    self.ref,
                    loc,
                    status=as_int(rec.get("http_status")),
                    title=title,
                    redirect=redirect,
                    ip=ip,
                )
            except InvalidTargetError:
                result.warnings.append(f"Kayıt atlandı: {loc} geçersiz url")
                result.status = ParseStatus.PARTIAL
                continue
            result.observations.append(ep)
            url_key = ep.attributes["url"]

            seen: set[str] = set()
            for name, plugin in sorted(plugins.items()):
                if not _is_technology(name) or not isinstance(plugin, dict):
                    continue
                obs = technology_observation(
                    url_key, name, _first(plugin, "version"), self.ref, f"{loc}/plugins/{name}"
                )
                if obs and obs.attributes["name"] not in seen:
                    seen.add(obs.attributes["name"])
                    result.observations.append(obs)
            server = _first(plugins.get("HTTPServer", {}), "string")
            if server:
                sname, sver = split_server_header(server)
                obs = technology_observation(
                    url_key,
                    sname,
                    sver,
                    self.ref,
                    f"{loc}/plugins/HTTPServer",
                    category="web-server",
                )
                if obs and obs.attributes["name"] not in seen:
                    seen.add(obs.attributes["name"])
                    result.observations.append(obs)
        return result


PARSER = register(WhatWebJsonParser())
