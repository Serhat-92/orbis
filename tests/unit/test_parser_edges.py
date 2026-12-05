from __future__ import annotations

from pathlib import Path

import pytest

from aracim.core.exceptions import ParserNotFoundError
from aracim.core.models.enums import ParseStatus
from aracim.parsers import base as pbase
from aracim.parsers.base import ParseContext, get_parser
from aracim.parsers.nmap_xml import NmapXmlParser

HEAD = '<?xml version="1.0"?><nmaprun version="7.95" start="notanumber">'
TAIL = '<runstats><finished time="1"/></runstats></nmaprun>'


def parse(tmp_path: Path, body: str, *, tail: str = TAIL):  # type: ignore[no-untyped-def]
    p = tmp_path / "x.xml"
    p.write_text(HEAD + body + tail)
    return NmapXmlParser().parse(p, ParseContext("t"))


def test_missing_file(tmp_path: Path) -> None:
    r = NmapXmlParser().parse(tmp_path / "nope.xml", ParseContext("t"))
    assert r.status is ParseStatus.FAILED


def test_too_large(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import aracim.parsers.nmap_xml as mod

    monkeypatch.setattr(mod, "MAX_INPUT_BYTES", 10)
    p = tmp_path / "x.xml"
    p.write_text(HEAD + TAIL)
    assert NmapXmlParser().parse(p, ParseContext("t")).status is ParseStatus.FAILED


def test_unfinished_run_partial(tmp_path: Path) -> None:
    r = parse(tmp_path, "", tail="</nmaprun>")
    assert r.status is ParseStatus.PARTIAL


def test_host_edge_cases(tmp_path: Path) -> None:
    body = (
        '<host><address addr="999.1.1.1" addrtype="ipv4"/></host>'
        '<host><address addr="aa:bb" addrtype="mac"/></host>'
        '<host starttime="x"><status state="up"/><address addr="2001:DB8::5" addrtype="ipv6"/>'
        '<address addr="AA:BB:CC:DD:EE:FF" addrtype="mac"/>'
        '<hostnames><hostname name="-bad-" type="user"/></hostnames>'
        '<ports><port protocol="tcp" portid="x"/><port protocol="udp" portid="53">'
        '<state state="open"/><service name="domain" conf="z"/></port></ports>'
        '<os><osmatch name="Linux 5.X" accuracy="95"/></os></host>'
    )
    r = parse(tmp_path, body)
    assert r.status is ParseStatus.PARTIAL
    host = next(o for o in r.observations if o.type == "host")
    assert host.subject_key == "2001:db8::5" and host.attributes["mac"] == "AA:BB:CC:DD:EE:FF"
    assert host.attributes["ip_version"] == 6
    svc = next(o for o in r.observations if o.type == "service")
    assert svc.subject_key == "2001:db8::5:udp/53" and svc.attributes["conf"] is None
    assert next(o for o in r.observations if o.type == "os_guess").attributes["accuracy"] == 95
    assert sum("Kayıt atlandı" in w for w in r.warnings) == 3


def test_unknown_parser() -> None:
    with pytest.raises(ParserNotFoundError):
        get_parser("nope@1")
    assert pbase.parser_ref(get_parser("nmap_xml@1")) == "nmap_xml@1"
