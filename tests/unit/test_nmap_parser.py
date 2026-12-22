from __future__ import annotations

import json
from pathlib import Path

import pytest

from orbis.core.models.enums import ParseStatus
from orbis.parsers.base import ParseContext, get_parser
from orbis.parsers.nmap_xml import NmapXmlParser
from tests.conftest import FIXTURES
from tests.golden.update_golden import golden_path, render

NMAP = FIXTURES / "nmap"  # gerçek lab çıktıları
SYN = FIXTURES / "synthetic" / "nmap"  # elle hazırlanmış sürüm/kenar durumları
ALL = sorted(NMAP.rglob("*.xml"))


@pytest.mark.parametrize("fixture", ALL, ids=lambda p: str(p.relative_to(NMAP)))
def test_golden(fixture: Path) -> None:
    expected = json.loads(golden_path(fixture).read_text(encoding="utf-8"))
    assert render(fixture) == expected


def parse(rel: str):  # type: ignore[no-untyped-def]
    return NmapXmlParser().parse(SYN / rel, ParseContext("t"))


def test_registry() -> None:
    assert get_parser("nmap_xml@1").id == "nmap_xml"


@pytest.mark.parametrize("version_dir", ["7.94", "7.95"])
def test_basic_services_two_versions(version_dir: str) -> None:
    r = parse(f"{version_dir}/basic_services.xml")
    assert r.status is ParseStatus.OK
    svcs = {o.subject_key: o.attributes for o in r.observations if o.type == "service"}
    assert svcs["192.0.2.10:tcp/22"]["product"] == "OpenSSH"
    assert svcs["192.0.2.10:tcp/80"]["version"] == "2.4.41"


def test_details() -> None:
    r = parse("7.95/basic_services.xml")
    by_type: dict[str, list] = {}
    for o in r.observations:
        by_type.setdefault(o.type, []).append(o)
    assert len(by_type["host"]) == 2
    assert [o.subject_key for o in by_type["hostname"]] == ["app.example.com", "app.example.com"]
    assert by_type["scaninfo"][0].attributes["numservices"] == 1000
    filt = next(o for o in by_type["service"] if o.attributes["port"] == 8080)
    assert filt.attributes["state"] == "filtered"
    assert (
        next(o for o in by_type["service"] if o.attributes["port"] == 443).attributes["tunnel"]
        == "ssl"
    )
    assert by_type["service"][0].locator == "/nmaprun/host[1]/ports/port[1]"
    assert all(o.parser_id == "nmap_xml@1" for o in r.observations)


def test_empty_result() -> None:
    r = parse("7.95/host_down.xml")
    assert r.status is ParseStatus.OK
    assert [o.type for o in r.observations] == ["scaninfo"]


def test_truncated_is_partial_and_keeps_data() -> None:
    r = parse("7.95/truncated.xml")
    assert r.status is ParseStatus.PARTIAL
    assert any(o.subject_key == "192.0.2.10:tcp/22" for o in r.observations)
    assert not any(o.subject_key.startswith("192.0.2.11") for o in r.observations)


def test_not_xml(tmp_path: Path) -> None:
    p = tmp_path / "x.xml"
    p.write_text("this is not xml")
    assert NmapXmlParser().parse(p, ParseContext("t")).status is ParseStatus.FAILED
    p.write_text("")
    assert NmapXmlParser().parse(p, ParseContext("t")).status is ParseStatus.FAILED
    p.write_text("<?xml version='1.0'?><other/>")
    assert NmapXmlParser().parse(p, ParseContext("t")).status is ParseStatus.FAILED


def test_unsupported_version_is_partial(tmp_path: Path) -> None:
    src = (SYN / "7.95/basic_services.xml").read_text().replace('version="7.95"', 'version="6.40"')
    p = tmp_path / "old.xml"
    p.write_text(src)
    r = NmapXmlParser().parse(p, ParseContext("t"))
    assert r.status is ParseStatus.PARTIAL
    assert any("desteklenen aralık" in w for w in r.warnings)


def test_bad_records_skipped(tmp_path: Path) -> None:
    src = (SYN / "7.95/basic_services.xml").read_text().replace('portid="3306"', 'portid="99999"')
    p = tmp_path / "bad.xml"
    p.write_text(src)
    r = NmapXmlParser().parse(p, ParseContext("t"))
    assert r.status is ParseStatus.PARTIAL
    assert not any(o.subject_key.endswith("/99999") for o in r.observations)


def test_real_lab_services() -> None:
    r = NmapXmlParser().parse(NMAP / "7.993/lab_services.xml", ParseContext("t"))
    assert r.status is ParseStatus.OK and r.tool_version == "7.993"
    svcs = {o.subject_key: o.attributes for o in r.observations if o.type == "service"}
    assert svcs["192.0.2.10:tcp/18080"]["product"] == "nginx"
    assert svcs["192.0.2.10:tcp/12222"]["name"] == "ssh"


def test_real_no_open_ports() -> None:
    r = NmapXmlParser().parse(NMAP / "7.993/no_open_ports.xml", ParseContext("t"))
    assert r.status is ParseStatus.OK
    states = {o.attributes["state"] for o in r.observations if o.type == "service"}
    assert states == {"closed"}


def test_real_truncated() -> None:
    r = NmapXmlParser().parse(NMAP / "7.993/lab_services_truncated.xml", ParseContext("t"))
    assert r.status in (ParseStatus.PARTIAL, ParseStatus.FAILED)


def test_real_deep_profile_capture() -> None:
    """Lab'da gerçek deep profili (nmap 7.993): NSE betik çıktısı ayrıştırılır; argv'de ifade tek
    öğe; dış servise ya da yayına giden betik (http-open-proxy, socks-open-proxy) çalışmadı."""
    import yaml

    from orbis.adapters.nmap.nse import NSE_PROFILE_EXPRESSION

    fixture = NMAP / "7.993/lab_deep.xml"
    argv = yaml.safe_load(fixture.with_suffix(".meta.yaml").read_text(encoding="utf-8"))["argv"]
    at = argv.index("--script")
    assert argv[at + 1] == NSE_PROFILE_EXPRESSION and argv.count("--script") == 1
    r = NmapXmlParser().parse(fixture, ParseContext("t"))
    assert r.status is ParseStatus.OK
    ids = {o.attributes["id"] for o in r.observations if o.type == "script"}
    assert {"http-title", "http-server-header", "ssl-cert"} <= ids
    assert not ids & {"http-open-proxy", "socks-open-proxy"}
    assert not any(i.startswith("broadcast-") for i in ids)
