"""Replay kabul testi için **bilerek değiştirilmiş** ``nmap_xml@2`` (yalnızca test).

``nmap_xml@1``'in çıktısını şöyle değiştirir: 3306/tcp servisi kaybolur, 80/tcp'nin ürün adı
değişir, yeni bir ad (``replay-v2.example.com``) eklenir. Replay'in "önce/sonra" karşılaştırması
ve ``apply`` bu farkları görmelidir.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from orbis.core.models.observation import OBS_HOSTNAME, OBS_SERVICE, Observation
from orbis.parsers.base import ParseContext, ParseResult, get_parser, register


class NmapXmlV2:
    id = "nmap_xml"
    version = 2

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        base = get_parser("nmap_xml@1").parse(raw, ctx)
        out: list[Observation] = []
        for original in base.observations:
            o = replace(original, parser_id="nmap_xml@2")
            if o.type == OBS_SERVICE and o.attributes.get("port") == 3306:
                continue
            if o.type == OBS_SERVICE and o.attributes.get("port") == 80:
                o = replace(o, attributes={**o.attributes, "product": "Apache httpd (v2)"})
            out.append(o)
        out.append(
            Observation(
                OBS_HOSTNAME,
                "replay-v2.example.com",
                {"name": "replay-v2.example.com", "ip": "192.0.2.10"},
                "replay:v2",
                "nmap_xml@2",
            )
        )
        return ParseResult(out, list(base.warnings), base.status, base.tool_version)


PARSER = register(NmapXmlV2())
