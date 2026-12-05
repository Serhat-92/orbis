"""Web parser'larının kenar durumları: bozuk, büyük, beklenmeyen yapılar."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aracim.core.models.enums import ParseStatus
from aracim.parsers import _web
from aracim.parsers.base import ParseContext, get_parser

CTX = ParseContext("t", target_hint=("http://192.0.2.10/",))


def parse(ref: str, path: Path, ctx: ParseContext = CTX):  # type: ignore[no-untyped-def]
    return get_parser(ref).parse(path, ctx)


def write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(content if isinstance(content, bytes) else content.encode())
    return p


@pytest.mark.parametrize(
    "ref", ["ffuf_json@1", "whatweb_json@1", "httpx_jsonl@1", "gobuster_text@1"]
)
def test_missing_file(tmp_path: Path, ref: str) -> None:
    assert parse(ref, tmp_path / "nope").status is ParseStatus.FAILED


@pytest.mark.parametrize(
    "ref", ["ffuf_json@1", "whatweb_json@1", "httpx_jsonl@1", "gobuster_text@1"]
)
def test_too_large(tmp_path: Path, ref: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import aracim.parsers.gobuster_text as g
    import aracim.parsers.httpx_jsonl as h
    import aracim.parsers.whatweb_json as w

    monkeypatch.setattr(_web, "MAX_JSON_BYTES", 4)
    monkeypatch.setattr(w, "MAX_JSON_BYTES", 4)
    monkeypatch.setattr(h, "MAX_INPUT_BYTES", 4)
    monkeypatch.setattr(g, "MAX_INPUT_BYTES", 4)
    p = write(tmp_path, "big", '{"results": []}\n')
    assert parse(ref, p).status is ParseStatus.FAILED


def test_ffuf_structure_errors(tmp_path: Path) -> None:
    assert parse("ffuf_json@1", write(tmp_path, "a.json", "[]")).status is ParseStatus.FAILED
    r = parse(
        "ffuf_json@1",
        write(
            tmp_path,
            "b.json",
            json.dumps({"results": [1, {"status": 200}], "config": {"url": None}}),
        ),
    )
    assert r.status is ParseStatus.PARTIAL and r.observations == []
    assert any("config.url" in w for w in r.warnings)


def test_gobuster_bad_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = write(tmp_path, "g.txt", "admin (Status: 200) [Size: 1]\n")
    bad_hint = ParseContext("t", target_hint=("ftp://x/",))
    assert parse("gobuster_text@1", p, bad_hint).status is ParseStatus.FAILED
    no_slash = ParseContext("t", target_hint=("http://192.0.2.10/base",))
    assert [o.subject_key for o in parse("gobuster_text@1", p, no_slash).observations] == [
        "http://192.0.2.10/base/admin"
    ]
    monkeypatch.setattr("aracim.parsers.gobuster_text.MAX_LINE_BYTES", 10)
    long = write(tmp_path, "l.txt", "x" * 50 + "\n\n")
    r = parse("gobuster_text@1", long)
    assert r.status is ParseStatus.PARTIAL


def test_gobuster_unencodable_path_skipped(tmp_path: Path) -> None:
    p = write(tmp_path, "g.txt", "%zz/\x7f (Status: 200)\n")
    r = parse("gobuster_text@1", p)
    assert r.status in (ParseStatus.PARTIAL, ParseStatus.OK)


def test_whatweb_edges(tmp_path: Path) -> None:
    assert parse("whatweb_json@1", write(tmp_path, "e.json", "   ")).status is ParseStatus.OK
    garbage = write(tmp_path, "g.json", "[\n{not json\n")
    assert parse("whatweb_json@1", garbage).status is ParseStatus.FAILED
    single = write(tmp_path, "s.json", json.dumps({"target": "http://192.0.2.10/", "plugins": "x"}))
    r = parse("whatweb_json@1", single)
    assert r.status is ParseStatus.OK and [o.type for o in r.observations] == ["endpoint"]
    mixed = write(
        tmp_path,
        "m.json",
        json.dumps(
            [
                "nope",
                {"target": "javascript:alert(1)"},
                {
                    "target": "http://192.0.2.10/",
                    "plugins": {
                        "Apache": {"version": ["2.4"]},
                        "Apache2": {"version": ["2.4"]},
                        "BadPlugin": "x",
                        "HTTPServer": {"string": ["Apache/2.4"]},
                        "RedirectLocation": {"string": ["::::"]},
                    },
                },
            ]
        ),
    )
    r = parse("whatweb_json@1", mixed)
    assert r.status is ParseStatus.PARTIAL
    techs = [o.attributes["name"] for o in r.observations if o.type == "technology"]
    assert techs == ["apache-httpd"]  # takma adlar ve HTTPServer tekilleştirilir


def test_httpx_edges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        json.dumps(
            {
                "url": "http://192.0.2.10",
                "host": "not-an-ip",
                "a": ["192.0.2.10"],
                "tech": ["X:1", 5, "X:1"],
                "webserver": "X/1",
            }
        ),
        json.dumps({"url": "javascript:x"}),
        json.dumps({"input": "no url"}),
        json.dumps(["array"]),
        json.dumps({"url": "http://192.0.2.11", "a": ["bad"], "technologies": "notalist"}),
    ]
    r = parse("httpx_jsonl@1", write(tmp_path, "h.jsonl", "\n".join(lines) + "\n"))
    assert r.status is ParseStatus.PARTIAL
    eps = {o.subject_key: o.attributes for o in r.observations if o.type == "endpoint"}
    assert eps["http://192.0.2.10/"]["ip"] == "192.0.2.10"
    assert eps["http://192.0.2.11/"]["ip"] is None
    assert [o.attributes["name"] for o in r.observations if o.type == "technology"] == ["x"]
    only_bad = write(tmp_path, "b.jsonl", "garbage\n")
    assert parse("httpx_jsonl@1", only_bad).status is ParseStatus.FAILED
    monkeypatch.setattr(_web, "MAX_LINE_BYTES", 5)
    assert (
        parse("httpx_jsonl@1", write(tmp_path, "l.jsonl", lines[0] + "\n")).status
        is ParseStatus.FAILED
    )


def test_web_helpers() -> None:
    assert _web.clip(None) is None
    assert _web.as_int(True) is None and _web.as_int("12") == 12 and _web.as_int("x") is None
    assert _web.technology_observation("http://x/", "!!!", None, "p", "l") is None


def test_whatweb_vulnerability_heuristics_are_not_technologies(tmp_path: Path) -> None:
    """Gerçek WhatWeb 0.6.4 çıktısı: başlıktaki <script>, Vulnerable-To-XSS eklentisini
    tetikler ve 'version' alanına hedefin kontrol ettiği metni koyar."""
    rec = {
        "target": "http://192.0.2.10:18080/",
        "http_status": 200,
        "plugins": {
            "nginx": {"version": ["1.27.5"]},
            "Vulnerable-To-XSS": {"certainty": 25, "version": ['["", "alert(1)"] ']},
            "X-Content-Type-Options": {},
            "Weird": {"version": ["<script>alert(1)</script>"]},
        },
    }
    r = parse("whatweb_json@1", write(tmp_path, "w.json", json.dumps([rec])))
    techs = {
        o.attributes["name"]: o.attributes["version"]
        for o in r.observations
        if o.type == "technology"
    }
    assert "vulnerable-to-xss" not in techs and "x-content-type-options" not in techs
    assert techs["nginx"] == "1.27.5"
    assert techs["weird"] is None  # sürüme benzemeyen değer saklanmaz
