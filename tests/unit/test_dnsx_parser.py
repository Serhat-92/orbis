"""dnsx_jsonl@1: gerçek lab çıktısı (dnsx 1.3.1, CoreDNS) ve kenar durumları."""

from __future__ import annotations

import json
from pathlib import Path

from orbis.adapters.base import CoverageClaim
from orbis.core.models.enums import ParseStatus
from orbis.intelligence.coverage import dns_claims
from orbis.parsers.base import ParseContext, get_parser
from tests.conftest import FIXTURES

DNSX = FIXTURES / "dnsx" / "1.3"


def parse(path: Path):  # type: ignore[no-untyped-def]
    return get_parser("dnsx_jsonl@1").parse(path, ParseContext("t"))


def by_name(rel: str) -> dict[str, dict[str, object]]:
    return {o.subject_key: o.attributes for o in parse(DNSX / rel).observations}


def test_real_basic() -> None:
    r = by_name("basic.jsonl")
    assert r["web.lab.example"]["a"] == ["192.0.2.10"]
    assert r["ext.lab.example"]["a"] == ["198.51.100.7"]  # kapsam dışı belgeleme adresi
    assert r["saas.lab.example"]["cname"] == ["svc.partner.example"]
    assert r["alias.lab.example"]["cname"] == ["web.lab.example"]
    assert r["missing.lab.example"]["rcode"] == "NXDOMAIN"
    assert r["v6.lab.example"]["rcode"] == "NOERROR" and r["v6.lab.example"]["a"] == []
    probe = r["orbis-wildcard-probe-q7x2.lab.example"]
    assert probe["probe"] is True and probe["rcode"] == "NXDOMAIN"
    assert not any(a["wildcard"] for a in r.values())  # lab.example wildcard değil


def test_real_wildcard_detection() -> None:
    r = by_name("wildcard.jsonl")
    assert r["a.wild.lab.example"]["wildcard"] is True
    assert r["b.wild.lab.example"]["wildcard_parent"] == "wild.lab.example"
    assert r["web.lab.example"]["wildcard"] is False  # farklı üst alan
    assert r["orbis-wildcard-probe-q7x2.wild.lab.example"]["probe"] is True


def test_real_nxdomain_empty_truncated() -> None:
    assert {a["rcode"] for a in by_name("nxdomain.jsonl").values()} == {"NXDOMAIN"}
    empty = parse(DNSX / "empty.jsonl")
    assert empty.status is ParseStatus.OK and empty.observations == []
    assert parse(DNSX / "truncated.jsonl").status is ParseStatus.PARTIAL


def test_dns_resolve_coverage_from_real_output() -> None:
    obs = parse(DNSX / "basic.jsonl").observations
    claims = [
        CoverageClaim(n, "dns_resolve", "A,CNAME")
        for n in ("missing.lab.example", "web.lab.example", "never.lab.example")
    ]
    result = {c.target: c.result for c in dns_claims(claims, obs)}
    assert result == {
        "missing.lab.example": None,
        "web.lab.example": None,
        "never.lab.example": "failed",
    }


def test_untrusted_answers(tmp_path: Path) -> None:
    lines = [
        {
            "host": "WEB.Lab.Example.",
            "a": ["192.0.2.10", "999.1.1.1", "192.0.2.10"],
            "cname": ["-bad-"],
            "status_code": "NOERROR",
            "resolver": ["192.0.2.53:53", "192.0.2.53:53"],
        },
        {"host": "x;rm -rf.lab.example", "status_code": "NOERROR"},
        {"nohost": True},
    ]
    p = tmp_path / "raw.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n")
    r = parse(p)
    assert r.status is ParseStatus.PARTIAL
    (o,) = r.observations
    assert o.subject_key == "web.lab.example"
    assert o.attributes["a"] == ["192.0.2.10"] and o.attributes["cname"] == []
    assert o.attributes["resolver"] == "192.0.2.53:53"
    assert parse(tmp_path / "missing.jsonl").status is ParseStatus.FAILED
