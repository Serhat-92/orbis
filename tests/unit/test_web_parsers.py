from __future__ import annotations

import json
from pathlib import Path

import pytest

from aracim.core.models.enums import ParseStatus
from aracim.normalize.technology import normalize_technology, split_server_header
from aracim.parsers.base import ParseContext, get_parser
from tests.conftest import FIXTURES
from tests.golden.update_golden import fixtures, golden_path, render

WEB = [(t, p) for t, p in fixtures() if t != "nmap"]


@pytest.mark.parametrize(
    ("tool", "fixture"), WEB, ids=[f"{t}/{p.parent.name}/{p.name}" for t, p in WEB]
)
def test_golden(tool: str, fixture: Path) -> None:
    expected = json.loads(golden_path(fixture, tool).read_text(encoding="utf-8"))
    assert render(fixture, tool) == expected


def parse(ref: str, rel: str, hint: tuple[str, ...] = ()):  # type: ignore[no-untyped-def]
    return get_parser(ref).parse(FIXTURES / rel, ParseContext("t", target_hint=hint))


def test_ffuf() -> None:
    r = parse("ffuf_json@1", "ffuf/2.1/basic.json")
    assert r.status is ParseStatus.PARTIAL  # javascript: URL'si atlandı
    eps = {o.subject_key: o.attributes for o in r.observations}
    assert eps["http://192.0.2.10/admin"]["redirect_to"] == "http://192.0.2.10/admin/"
    assert eps["http://192.0.2.10/index.php"]["params"] == ["x"]  # sorgu dizesi anahtara girmez
    assert eps["http://192.0.2.10/backup"]["status_code"] == 403
    assert parse("ffuf_json@1", "ffuf/2.1/empty.json").status is ParseStatus.OK
    assert parse("ffuf_json@1", "ffuf/2.1/truncated.json").status is ParseStatus.FAILED


def test_whatweb() -> None:
    r = parse("whatweb_json@1", "whatweb/0.5/basic.json")
    techs = {
        (o.attributes["url"], o.attributes["name"], o.attributes["version"])
        for o in r.observations
        if o.type == "technology"
    }
    assert ("http://192.0.2.10/", "apache-httpd", "2.4.41") in techs
    assert ("http://192.0.2.10/", "jquery", "3.5.1") in techs
    assert ("https://192.0.2.11/", "nginx", "1.18.0") in techs
    assert not any(t[1] in ("country", "ip", "title", "cookies") for t in techs)
    ep = next(o for o in r.observations if o.subject_key == "http://192.0.2.10/")
    assert ep.attributes["title"].startswith("<script>")  # ham saklanır; gösterimde kaçışlanır
    assert ep.attributes["ip"] == "192.0.2.10"
    redirect = next(o for o in r.observations if o.subject_key == "https://192.0.2.11/")
    assert redirect.attributes["redirect_to"] == "https://192.0.2.11/login"
    t = parse("whatweb_json@1", "whatweb/0.5/truncated.json")
    assert t.status is ParseStatus.PARTIAL and t.observations


def test_httpx() -> None:
    r = parse("httpx_jsonl@1", "httpx/1.6/basic.jsonl")
    assert r.status is ParseStatus.PARTIAL
    eps = {o.subject_key: o.attributes for o in r.observations if o.type == "endpoint"}
    assert "http://192.0.2.99/" not in eps  # failed: true atlanır
    assert eps["http://192.0.2.13/"]["status_code"] == 404  # eski alan adları
    assert eps["https://app.example.com:8443/"]["ip"] == "192.0.2.12"
    names = {o.attributes["name"] for o in r.observations if o.type == "technology"}
    assert {"apache-httpd", "php", "grafana"} <= names


@pytest.mark.parametrize("version", ["3.6", "3.8"])
def test_gobuster_formats(version: str) -> None:
    r = parse("gobuster_text@1", f"gobuster/{version}/basic.txt", ("http://192.0.2.10/",))
    urls = {o.subject_key for o in r.observations}
    assert "http://192.0.2.10/admin" in urls
    assert all(o.attributes["text_fallback"] for o in r.observations)
    admin = next(o for o in r.observations if o.subject_key == "http://192.0.2.10/admin")
    assert admin.attributes["redirect_to"] == "http://192.0.2.10/admin/"


def test_gobuster_edge_cases(tmp_path: Path) -> None:
    assert (
        parse("gobuster_text@1", "gobuster/3.8/empty.txt", ("http://192.0.2.10/",)).status
        is ParseStatus.OK
    )
    assert (
        parse("gobuster_text@1", "gobuster/3.8/basic.txt").status is ParseStatus.FAILED
    )  # temel URL yok
    p = tmp_path / "ansi.txt"
    p.write_bytes(b"\x1b[32m/admin\x1b[0m (Status: 200) [Size: 1]\n")
    r = get_parser("gobuster_text@1").parse(
        p, ParseContext("t", target_hint=("http://192.0.2.10/base",))
    )
    assert [o.subject_key for o in r.observations] == ["http://192.0.2.10/base/admin"]


@pytest.mark.parametrize(
    ("raw", "canon"),
    [
        ("Apache httpd", "apache-httpd"),
        ("Apache", "apache-httpd"),
        ("apache2", "apache-httpd"),
        ("Apache HTTP Server", "apache-httpd"),
        ("Microsoft-IIS", "microsoft-iis"),
        ("JQuery", "jquery"),
        ("Some New Thing", "some-new-thing"),
    ],
)
def test_technology_names(raw: str, canon: str) -> None:
    assert normalize_technology(raw) == canon
    assert normalize_technology(canon) == canon


def test_server_header() -> None:
    assert split_server_header("Apache/2.4.41 (Ubuntu)") == ("Apache", "2.4.41")
    assert split_server_header("nginx") == ("nginx", None)
