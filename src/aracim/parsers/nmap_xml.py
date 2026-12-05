"""``nmap_xml@1``: Nmap XML çıktısı → gözlemler.

- XXE / billion laughs korumalı (defusedxml: entity ve harici referans yasak) — T3.
- Akışlı (iterparse): her ``<host>`` işlendikten sonra bellekten atılır.
- Toleranslı: kesilmiş dosyada o ana kadarki gözlemler korunur → PARTIAL.
- Desteklenmeyen sürümde PARTIAL; sessizce yanlış veri üretmez.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element  # yalnızca tip ipucu  # noqa: TID251

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError as XMLParseError
from defusedxml.ElementTree import iterparse

from aracim.core.exceptions import InvalidTargetError
from aracim.core.models.enums import ParseStatus
from aracim.core.models.observation import (
    OBS_HOST,
    OBS_HOSTNAME,
    OBS_OS_GUESS,
    OBS_SCANINFO,
    OBS_SCRIPT,
    OBS_SERVICE,
    Observation,
    service_key,
)
from aracim.normalize import normalize_hostname, normalize_ip
from aracim.parsers.base import MAX_INPUT_BYTES, ParseContext, ParseResult, register
from aracim.plugins.manifest import version_satisfies

SUPPORTED = ">=7.90,<8"
MAX_SCRIPT_OUTPUT = 64 * 1024


def _ts(value: str | None) -> datetime | None:
    if value and value.isdigit():
        return datetime.fromtimestamp(int(value), UTC)
    return None


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


class NmapXmlParser:
    id = "nmap_xml"
    version = 1

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            size = raw.stat().st_size
        except OSError as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"Ham dosya okunamadı: {exc}")
            return result
        if size == 0:
            result.status = ParseStatus.FAILED
            result.warnings.append("Ham dosya boş.")
            return result
        if size > MAX_INPUT_BYTES:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"Ham dosya çok büyük ({size} bayt).")
            return result

        saw_root = False
        finished = False
        host_index = 0
        scaninfo_index = 0
        scan_start: datetime | None = None
        try:
            for event, elem in iterparse(
                str(raw),
                events=("start", "end"),
                # Gerçek Nmap çıktısı ``<!DOCTYPE nmaprun>`` içerir; DTD'ye izin verilir
                # ama varlık (entity) bildirimleri ve harici referanslar yasaktır.
                forbid_dtd=False,
                forbid_entities=True,
                forbid_external=True,
            ):
                if event == "start":
                    if elem.tag == "nmaprun":
                        saw_root = True
                        version = elem.get("version")
                        result.tool_version = version
                        scan_start = _ts(elem.get("start"))
                    continue
                tag = elem.tag
                if tag == "scaninfo":
                    scaninfo_index += 1
                    result.observations.append(
                        Observation(
                            type=OBS_SCANINFO,
                            subject_key=f"{elem.get('protocol', 'tcp')}:{elem.get('type', '')}",
                            attributes={
                                "scan_type": elem.get("type"),
                                "protocol": elem.get("protocol"),
                                "numservices": _int(elem.get("numservices")),
                                "services": elem.get("services", ""),
                            },
                            locator=f"/nmaprun/scaninfo[{scaninfo_index}]",
                            parser_id=self.ref,
                            observed_at=scan_start,
                        )
                    )
                elif tag == "host":
                    host_index += 1
                    self._host(elem, host_index, result, scan_start)
                    elem.clear()
                elif tag == "runstats":
                    finished = elem.find("finished") is not None
        except (XMLParseError, DefusedXmlException) as exc:
            result.warnings.append(f"XML ayrıştırma hatası: {exc}")
            if not saw_root:
                result.status = ParseStatus.FAILED
                return result
            result.status = ParseStatus.PARTIAL
        else:
            if not saw_root:
                result.status = ParseStatus.FAILED
                result.warnings.append("Nmap XML kök öğesi (nmaprun) bulunamadı.")
                return result
            if not finished:
                result.warnings.append("runstats/finished yok: tarama tamamlanmamış olabilir.")
                result.status = ParseStatus.PARTIAL

        version = result.tool_version or ctx.tool_version
        if version and not version_satisfies(version, SUPPORTED):
            result.warnings.append(
                f"Nmap sürümü {version} desteklenen aralık dışında ({SUPPORTED})."
            )
            result.status = ParseStatus.PARTIAL
        if any(w.startswith("Kayıt atlandı") for w in result.warnings) and (
            result.status is ParseStatus.OK
        ):
            result.status = ParseStatus.PARTIAL
        return result

    # ------------------------------------------------------------------ host
    def _host(
        self, host: Element, idx: int, result: ParseResult, scan_start: datetime | None
    ) -> None:
        loc = f"/nmaprun/host[{idx}]"
        observed = _ts(host.get("starttime")) or scan_start
        ip: str | None = None
        mac: str | None = None
        for addr in host.findall("address"):
            atype = addr.get("addrtype")
            if atype in ("ipv4", "ipv6") and ip is None:
                try:
                    ip = normalize_ip(addr.get("addr", ""))
                except InvalidTargetError:
                    result.warnings.append(f"Kayıt atlandı: {loc} geçersiz adres")
                    return
            elif atype == "mac":
                mac = addr.get("addr")
        if ip is None:
            result.warnings.append(f"Kayıt atlandı: {loc} IP adresi yok")
            return

        status = host.find("status")
        hostnames: list[dict[str, str]] = []
        for i, hn in enumerate(host.findall("hostnames/hostname"), start=1):
            try:
                name = normalize_hostname(hn.get("name", ""))
            except InvalidTargetError:
                result.warnings.append(f"{loc}/hostnames/hostname[{i}] geçersiz ad atlandı")
                continue
            hostnames.append({"name": name, "type": hn.get("type", "")})
            result.observations.append(
                Observation(
                    type=OBS_HOSTNAME,
                    subject_key=name,
                    attributes={"ip": ip, "record_type": hn.get("type", "")},
                    locator=f"{loc}/hostnames/hostname[{i}]",
                    parser_id=self.ref,
                    observed_at=observed,
                )
            )

        result.observations.append(
            Observation(
                type=OBS_HOST,
                subject_key=ip,
                attributes={
                    "ip": ip,
                    "ip_version": 6 if ":" in ip else 4,
                    "state": status.get("state") if status is not None else None,
                    "reason": status.get("reason") if status is not None else None,
                    "mac": mac,
                    "hostnames": [h["name"] for h in hostnames],
                },
                locator=loc,
                parser_id=self.ref,
                observed_at=observed,
            )
        )

        for pidx, port in enumerate(host.findall("ports/port"), start=1):
            self._port(port, ip, f"{loc}/ports/port[{pidx}]", result, observed)

        for oidx, match in enumerate(host.findall("os/osmatch"), start=1):
            result.observations.append(
                Observation(
                    type=OBS_OS_GUESS,
                    subject_key=ip,
                    attributes={
                        "name": match.get("name"),
                        "accuracy": _int(match.get("accuracy")),
                    },
                    locator=f"{loc}/os/osmatch[{oidx}]",
                    parser_id=self.ref,
                    observed_at=observed,
                )
            )

    def _port(
        self,
        port: Element,
        ip: str,
        loc: str,
        result: ParseResult,
        observed: datetime | None,
    ) -> None:
        transport = (port.get("protocol") or "").lower()
        portid = _int(port.get("portid"))
        if transport not in ("tcp", "udp", "sctp") or portid is None or not 1 <= portid <= 65535:
            result.warnings.append(f"Kayıt atlandı: {loc} geçersiz port")
            return
        state = port.find("state")
        svc = port.find("service")
        attrs: dict[str, Any] = {
            "ip": ip,
            "transport": transport,
            "port": portid,
            "state": state.get("state") if state is not None else None,
            "reason": state.get("reason") if state is not None else None,
            "name": None,
            "product": None,
            "version": None,
            "extrainfo": None,
            "tunnel": None,
            "method": None,
            "conf": None,
            "cpe": [],
        }
        if svc is not None:
            attrs.update(
                name=svc.get("name"),
                product=svc.get("product"),
                version=svc.get("version"),
                extrainfo=svc.get("extrainfo"),
                tunnel=svc.get("tunnel"),
                method=svc.get("method"),
                conf=_int(svc.get("conf")),
                cpe=[c.text for c in svc.findall("cpe") if c.text],
            )
        key = service_key(ip, transport, portid)
        result.observations.append(
            Observation(
                type=OBS_SERVICE,
                subject_key=key,
                attributes=attrs,
                locator=loc,
                parser_id=self.ref,
                observed_at=observed,
            )
        )
        for sidx, script in enumerate(port.findall("script"), start=1):
            output = (script.get("output") or "")[:MAX_SCRIPT_OUTPUT]
            result.observations.append(
                Observation(
                    type=OBS_SCRIPT,
                    subject_key=key,
                    attributes={"id": script.get("id"), "output": output},
                    locator=f"{loc}/script[{sidx}]",
                    parser_id=self.ref,
                    observed_at=observed,
                )
            )


PARSER = register(NmapXmlParser())
