"""``httpx_jsonl@2`` ve favicon yoklaması (korelasyon Seviye 3, Faz 7 dal 5).

Alan adları lab'a karşı yakalanmış gerçek httpx v1.13.0 çıktısından gelir
(``tests/fixtures/httpx/1.13/l3.jsonl``); ``@1`` değişmeden kayıtlı kalır.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from orbis.adapters.base import CommandSpec, ScanRequest
from orbis.adapters.httpx.adapter import HttpxAdapter, favicon_targets
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.core.plugin_guard import PluginOutputError, SpecContext, validate_spec
from orbis.parsers.base import ParseContext, get_parser
from orbis.parsers.httpx_jsonl_v2 import FAVICON_MAX_BYTES, favicon_ok, l3_attributes
from orbis.scope.rules import RuleAction

FIXTURES = Path(__file__).parents[1] / "fixtures" / "httpx" / "1.13"
WD = Path("/nonexistent/orbis-work")
L3_KEYS = {
    "body_sha256",
    "tls_fingerprint_sha256",
    "tls_subject_cn",
    "tls_subject_an",
    "tls_issuer_cn",
    "tls_self_signed",
    "favicon_sha256",
}


def endpoints(ref: str, fixture: Path) -> dict[str, dict[str, object]]:
    r = get_parser(ref).parse(fixture, ParseContext(scan_id="t"))
    return {o.attributes["url"]: o.attributes for o in r.observations if o.type == "endpoint"}


def test_v1_and_v2_coexist_and_v1_ignores_new_fields() -> None:
    assert get_parser("httpx_jsonl@1").version == 1
    assert get_parser("httpx_jsonl@2").version == 2
    v1 = endpoints("httpx_jsonl@1", FIXTURES / "l3.jsonl")
    v2 = endpoints("httpx_jsonl@2", FIXTURES / "l3.jsonl")
    assert v1.keys() == v2.keys() and len(v1) == 8
    for url, attrs in v1.items():
        assert not (attrs.keys() & L3_KEYS), url  # @1 çıktısı değişmedi
        extra = {k: v for k, v in v2[url].items() if k not in attrs}
        assert extra.keys() <= L3_KEYS  # @2 yalnızca ekler
        assert {k: v for k, v in v2[url].items() if k in attrs} == attrs


def test_v2_signals_from_real_lab_output() -> None:
    eps = endpoints("httpx_jsonl@2", FIXTURES / "l3.jsonl")
    a1, a2 = eps["https://192.0.2.10:18443/"], eps["https://192.0.2.11:18443/"]
    b = eps["https://192.0.2.11:18444/"]
    assert a1["tls_fingerprint_sha256"] == a2["tls_fingerprint_sha256"]
    assert a1["body_sha256"] == a2["body_sha256"]
    assert b["tls_fingerprint_sha256"] != a1["tls_fingerprint_sha256"]
    assert b["body_sha256"] != a1["body_sha256"]
    assert a1["tls_subject_an"] == ["lab.example.com"] and a1["tls_self_signed"] is True
    plain = eps["http://192.0.2.10:18080/"]
    assert "tls_fingerprint_sha256" not in plain and "body_sha256" in plain
    fav_a1 = eps["https://192.0.2.10:18443/favicon.ico"]
    fav_a2 = eps["https://192.0.2.11:18443/favicon.ico"]
    fav_b = eps["https://192.0.2.11:18444/favicon.ico"]
    assert fav_a1["favicon_sha256"] == fav_a2["favicon_sha256"] != fav_b["favicon_sha256"]
    # Ana sayfa favicon sinyali taşımaz (yalnızca /favicon.ico yanıtı)
    assert "favicon_sha256" not in a1


def test_favicon_404_is_not_a_signal() -> None:
    """Gerçek lab çıktısı: favicon'u olmayan sunucunun 404 sayfası favicon özeti üretmez."""
    eps = endpoints("httpx_jsonl@2", FIXTURES / "l3.jsonl")
    missing = eps["http://192.0.2.10:18080/favicon.ico"]
    assert missing["status_code"] == 404 and "favicon_sha256" not in missing


BODY = "a" * 64


def record(**over: object) -> dict[str, object]:
    rec: dict[str, object] = {
        "url": "https://192.0.2.10:18443/favicon.ico",
        "status_code": 200,
        "content_type": "image/x-icon",
        "content_length": 1150,
        "hash": {"body_sha256": BODY, "header_sha256": "b" * 64},
    }
    rec.update(over)
    return rec


@pytest.mark.parametrize(
    "over",
    [
        {"status_code": 404, "content_type": "text/html"},  # 404 sayfası
        {"status_code": 404, "content_type": "image/x-icon"},
        {"status_code": 301, "content_type": "text/html", "location": "/"},  # yönlendirme
        {"status_code": 302, "content_type": "image/x-icon"},
        {"content_type": "text/html"},  # 200 ama HTML (ör. SPA her yola index.html döner)
        {"content_type": "text/html; charset=utf-8"},
        {"content_type": None},
        {"content_length": 0},
        {"content_length": FAVICON_MAX_BYTES + 1},  # boyut sınırı
        {"url": "https://192.0.2.10:18443/"},  # favicon yolu değil
        {"url": "https://192.0.2.10:18443/static/favicon.ico"},
    ],
)
def test_favicon_negative_cases(over: dict[str, object]) -> None:
    attrs = l3_attributes(record(**over))
    assert "favicon_sha256" not in attrs
    assert attrs["body_sha256"] == BODY  # gövde özeti yine kaydedilir (tek başına yetmez)


def test_favicon_positive_and_header_hash_ignored() -> None:
    attrs = l3_attributes(record(content_type="image/vnd.microsoft.icon"))
    assert attrs == {"body_sha256": BODY, "favicon_sha256": BODY}
    assert favicon_ok("/favicon.ico", 200, "image/png", FAVICON_MAX_BYTES)


def test_identical_404_pages_of_different_apps_yield_no_favicon_signal(tmp_path: Path) -> None:
    """Farklı uygulamaların aynı (varsayılan) 404 sayfası aynı özete düşer: sinyal sayılmaz."""
    same_404 = {"status_code": 404, "content_type": "text/html", "content_length": 153}
    lines = [
        record(url="https://192.0.2.10:18443/favicon.ico", **same_404),
        record(url="https://192.0.2.11:18444/favicon.ico", **same_404),
    ]
    raw = tmp_path / "raw.jsonl"
    raw.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    eps = endpoints("httpx_jsonl@2", raw)
    assert len({e["body_sha256"] for e in eps.values()}) == 1
    assert not any("favicon_sha256" in e for e in eps.values())


@pytest.mark.parametrize(
    "bad",
    [
        {"hash": {"body_sha256": "not-a-digest"}},
        {"hash": "x"},
        {"tls": {"fingerprint_hash": {"sha256": "zz"}, "subject_cn": "x"}},
        {"tls": {"subject_an": ["x"] * 1000}},  # parmak izi yok → TLS öznitelikleri yok
    ],
)
def test_malformed_signal_fields_are_dropped(bad: dict[str, object]) -> None:
    attrs = l3_attributes({"url": "https://192.0.2.10/", **bad})
    assert not any(k.startswith("tls_") for k in attrs) and "favicon_sha256" not in attrs


def test_subject_names_are_capped() -> None:
    names = [f"n{i}.example" for i in range(500)]
    tls = {"fingerprint_hash": {"sha256": "c" * 64}, "subject_an": names}
    attrs = l3_attributes({"url": "https://192.0.2.10/", "tls": tls})
    assert len(attrs["tls_subject_an"]) == 50


# ------------------------------------------------------------ favicon yoklaması (adaptör)
def test_favicon_targets_stay_on_origin() -> None:
    got = favicon_targets(
        (
            "https://192.0.2.10:18443/",
            "https://192.0.2.10:18443/app/",  # aynı köken: tek favicon
            "http://192.0.2.11/x?y=1",
            "192.0.2.12",  # şemasız: türetilmez
            "https://192.0.2.13/favicon.ico",  # zaten favicon
        )
    )
    assert got == ("https://192.0.2.10:18443/favicon.ico", "http://192.0.2.11/favicon.ico")


def test_adapter_adds_favicon_only_when_asked() -> None:
    a = HttpxAdapter()
    plain = a.build(ScanRequest(("https://192.0.2.10:18443/",)), WD)
    assert plain.targets == ("https://192.0.2.10:18443/",)
    req = ScanRequest(("https://192.0.2.10:18443/",), options={"favicon": True})
    spec = a.build(req, WD)
    assert spec.targets == ("https://192.0.2.10:18443/", "https://192.0.2.10:18443/favicon.ico")
    assert "-favicon" not in spec.argv  # httpx'in sayfayı izleyen favicon bayrağı kullanılmaz
    assert {"-hash", "sha256", "-tls-grab"} <= set(spec.argv)
    validate_spec(spec, SpecContext.build(req, WD, a.manifest))  # ADR-013: köken içinde


def test_adr013_rejects_a_favicon_target_on_another_origin() -> None:
    """Favicon hedefi istenen kökenden türetilmemişse çekirdek doğrulaması reddeder."""

    class Leaky(HttpxAdapter):
        def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
            spec = super().build(request, workdir)
            other = "https://198.51.100.9/favicon.ico"  # hiçbir zaman bağlanılmaz
            return replace(spec, targets=(*spec.targets, other), argv=(*spec.argv, "-u", other))

    a = Leaky()
    req = ScanRequest(("https://192.0.2.10:18443/",), options={"favicon": True})
    with pytest.raises(PluginOutputError):
        validate_spec(a.build(req, WD), SpecContext.build(req, WD, a.manifest))


async def test_favicon_gets_its_own_scope_decision(app: Application, fake_web_tools: Path) -> None:
    """Favicon URL'si ayrı bir hedeftir: kendi kapsam kararı verilir; kapsam dışıysa reddedilir."""
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    req = ScanRequest(("https://192.0.2.10:18443/",), options={"favicon": True})
    p = await app.scans.prepare("httpx", req, dry_run=True)
    assert p.allowed, p.rejection
    decided = {d.target for d in p.decisions}
    assert decided == {"https://192.0.2.10:18443/", "https://192.0.2.10:18443/favicon.ico"}
    # Favicon yolunu dışlayan bir kural: favicon kararı ayrı verildiği için tarama reddedilir
    app.scope.add_rule(
        app.scope.build_rule(
            "https://192.0.2.10:18443/favicon.ico", RuleAction.EXCLUDE, (TestType.ACTIVE_WEB,)
        )
    )
    p2 = await app.scans.prepare("httpx", req, dry_run=True)
    assert not p2.allowed
    assert any("favicon.ico" in d.target and not d.allowed for d in p2.decisions)
