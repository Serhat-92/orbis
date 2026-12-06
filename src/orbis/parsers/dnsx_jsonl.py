"""``dnsx_jsonl@1``: ProjectDiscovery dnsx ``-json`` (JSONL) çıktısı → DNS gözlemleri.

- Her satır bir sorgulanan ad: ``host``, ``status_code`` (NOERROR/NXDOMAIN/…),
  ``a``, ``aaaa``, ``cname``, ``ttl``, ``resolver``.
- Adlar ve adresler normalize edilir (spec 7.5); geçersiz değerler atlanır ve uyarı olur.
- Wildcard tespiti: adaptörün eklediği sonda adı (``orbis-wildcard-probe-…``) çözümlendiyse
  o üst alan wildcard'dır; aynı üst alandaki ve sondanın IP kümesine giden adlar
  ``wildcard: true`` işaretlenir (spec 10.4). Sonda kayıtları ``probe: true`` taşır.
- DNS yanıtları hedefin (veya çözücünün) kontrolündedir: güvenilmeyen veri olarak işlenir.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from orbis.adapters.dnsx.adapter import WILDCARD_PROBE_LABEL
from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.enums import ParseStatus
from orbis.core.models.observation import OBS_DNS, Observation
from orbis.normalize import normalize_hostname, normalize_ip
from orbis.parsers._web import as_int, clip, iter_jsonl
from orbis.parsers.base import MAX_INPUT_BYTES, ParseContext, ParseResult, register

MAX_ANSWERS = 256


def _parent(name: str) -> str:
    return name.split(".", 1)[1] if "." in name else name


def _ips(values: Any, warnings: list[str], loc: str) -> list[str]:
    out: list[str] = []
    for v in values if isinstance(values, list) else []:
        try:
            ip = normalize_ip(str(v))
        except InvalidTargetError:
            warnings.append(f"Kayıt atlandı: {loc} geçersiz adres {clip(v, 64)!r}")
            continue
        if ip not in out:
            out.append(ip)
        if len(out) >= MAX_ANSWERS:
            break
    return out


def _names(values: Any, warnings: list[str], loc: str) -> list[str]:
    out: list[str] = []
    for v in values if isinstance(values, list) else []:
        try:
            name = normalize_hostname(str(v))
        except InvalidTargetError:
            warnings.append(f"Kayıt atlandı: {loc} geçersiz ad {clip(v, 64)!r}")
            continue
        if name not in out:
            out.append(name)
        if len(out) >= MAX_ANSWERS:
            break
    return out


class DnsxJsonlParser:
    id = "dnsx_jsonl"
    version = 1
    ref = "dnsx_jsonl@1"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        try:
            if raw.stat().st_size > MAX_INPUT_BYTES:
                raise ValueError("dosya çok büyük")
        except (OSError, ValueError) as exc:
            result.status = ParseStatus.FAILED
            result.warnings.append(f"dnsx çıktısı okunamadı: {exc}")
            return result

        bad = 0
        records: list[Observation] = []
        for lineno, rec, err in iter_jsonl(raw):
            loc = f"line:{lineno}"
            if err is not None or not isinstance(rec, dict) or not isinstance(rec.get("host"), str):
                bad += 1
                continue
            try:
                name = normalize_hostname(rec["host"])
            except InvalidTargetError:
                bad += 1
                continue
            rcode = str(rec.get("status_code") or "NOERROR").upper()[:16]
            resolver = rec.get("resolver")
            if isinstance(resolver, list):
                resolver = resolver[0] if resolver else None
            attrs = {
                "name": name,
                "rcode": rcode,
                "a": _ips(rec.get("a"), result.warnings, loc),
                "aaaa": _ips(rec.get("aaaa"), result.warnings, loc),
                "cname": _names(rec.get("cname"), result.warnings, loc),
                "ttl": as_int(rec.get("ttl")),
                "resolver": clip(resolver, 64),
                "probe": name.startswith(WILDCARD_PROBE_LABEL + "."),
                "wildcard": False,
            }
            records.append(Observation(OBS_DNS, name, attrs, loc, self.ref))

        # Wildcard tespiti: sonda çözümlendiyse aynı üst alan + aynı IP kümesi → wildcard
        wildcard_sets: dict[str, set[str]] = {}
        for o in records:
            a = o.attributes
            ips = set(a["a"]) | set(a["aaaa"])
            if a["probe"] and a["rcode"] == "NOERROR" and ips:
                wildcard_sets[_parent(o.subject_key)] = ips
        for o in records:
            a = o.attributes
            if a["probe"]:
                continue
            ips = set(a["a"]) | set(a["aaaa"])
            wset = wildcard_sets.get(_parent(o.subject_key))
            if wset and ips and ips <= wset:
                a["wildcard"] = True
                a["wildcard_parent"] = _parent(o.subject_key)

        result.observations.extend(records)
        if bad:
            result.warnings.append(f"Kayıt atlandı: {bad} satır ayrıştırılamadı")
        if bad or any(w.startswith("Kayıt atlandı") for w in result.warnings):
            result.status = ParseStatus.PARTIAL if records else ParseStatus.FAILED
        return result


PARSER = register(DnsxJsonlParser())
