"""R13: web araçlarında IP sabitleme ve DNS rebinding (Faz 4 dal 0).

Kapsam kontrolü ``app.example.com``'u kapsam içi ``192.0.2.10``'a çözer. Saldırgan DNS'i
kontrol ediyorsa araç isteği gönderirken ad ``198.51.100.7``'ye (kapsam dışı) çözülebilir.
Sabitlemede araç adı hiç çözmez: doğrulanan IP'ye bağlanır, ad Host başlığı (ve SNI) olur.
Sabitlenemeyen durumda süreç başlamadan hemen önce yeniden kontrol edilir.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import ScopeViolationError
from orbis.core.models.enums import TestType
from orbis.core.models.observation import Observation
from orbis.normalize.pinning import unpin_observation, unpin_url
from orbis.scope.rules import RuleAction, RuleKind
from tests.conftest import static_resolver

NAME = "app.example.com"
GOOD, EVIL = "192.0.2.10", "198.51.100.7"


@pytest.fixture
def table() -> dict[str, list[str]]:
    return {NAME: [GOOD]}


@pytest.fixture
def web(isolated_home: Path, table: dict[str, list[str]]) -> Iterator[Application]:
    a = Application(resolver=static_resolver(table))  # tablo testte değiştirilebilir
    a.workspaces.init("lab")
    tests = (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
    a.scope.add_rule(a.scope.build_rule(NAME, RuleAction.INCLUDE, tests, kind=RuleKind.DOMAIN))
    a.scope.add_rule(a.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, tests))
    yield a
    a.close()


def argv_of(fake_bindir: Path, workdir: Path) -> list[str]:
    files = sorted(workdir.glob("*.argv"))
    assert files, "araç hiç çalışmadı"
    return files[0].read_text().split("\x00")


# ------------------------------------------------------------------ geri çevirme


def test_unpin_url_respects_origin_boundary() -> None:
    pins = (("http://192.0.2.10:18080", "http://app.example.com:18080"),)
    assert unpin_url("http://192.0.2.10:18080/admin", pins) == "http://app.example.com:18080/admin"
    assert unpin_url("http://192.0.2.10:18080", pins) == "http://app.example.com:18080"
    assert unpin_url("http://192.0.2.10:18080?q=1", pins) == "http://app.example.com:18080?q=1"
    assert unpin_url("http://192.0.2.10:180801/", pins) == "http://192.0.2.10:180801/"
    bare = (("http://192.0.2.1", "http://app.example.com"),)
    assert unpin_url("http://192.0.2.10/", bare) == "http://192.0.2.10/"
    assert unpin_url("http://192.0.2.1:8080/", bare) == "http://192.0.2.1:8080/"
    assert unpin_url("http://192.0.2.1/x", bare) == "http://app.example.com/x"


def test_unpin_observation_keeps_the_ip() -> None:
    pins = (("http://192.0.2.10:18080", "http://app.example.com:18080"),)
    obs = Observation(
        "endpoint",
        "http://192.0.2.10:18080/admin",
        {
            "url": "http://192.0.2.10:18080/admin",
            "host": "192.0.2.10",
            "redirect_to": "http://192.0.2.10:18080/admin/",
            "ip": None,
            "status_code": 301,
        },
        "/results/0",
        "ffuf_json@1",
    )
    out = unpin_observation(obs, pins)
    assert out.subject_key == "http://app.example.com:18080/admin"
    assert out.attributes["host"] == NAME and out.attributes["ip"] == GOOD
    assert out.attributes["redirect_to"] == "http://app.example.com:18080/admin/"
    assert out.attributes["status_code"] == 301
    assert unpin_observation(obs, ()) is obs


# ------------------------------------------------------------------ sabitleme


async def test_ffuf_pins_http_name_to_checked_ip(web: Application, fake_web_tools: Path) -> None:
    p = await web.scans.prepare(
        "ffuf", ScanRequest(targets=(f"http://{NAME}:18080/",), options={"wordlist": __file__})
    )
    assert p.allowed, p.rejection
    argv = p.spec.argv
    assert f"http://{GOOD}:18080/FUZZ" in argv and NAME not in argv[argv.index("-u") + 1]
    assert argv[argv.index("-H") + 1] == f"Host: {NAME}:18080"
    assert "-sni" not in argv
    assert p.spec.url_pins == ((f"http://{GOOD}:18080", f"http://{NAME}:18080"),)
    assert [d.target for d in p.decisions] == [f"http://{GOOD}:18080/"]
    assert any("IP sabitleme" in w for w in p.warnings)


async def test_ffuf_https_also_sets_sni(web: Application, fake_web_tools: Path) -> None:
    p = await web.scans.prepare(
        "ffuf", ScanRequest(targets=(f"https://{NAME}/",), options={"wordlist": __file__})
    )
    argv = p.spec.argv
    assert f"https://{GOOD}/FUZZ" in argv
    assert argv[argv.index("-H") + 1] == f"Host: {NAME}"
    assert argv[argv.index("-sni") + 1] == NAME


async def test_pinned_results_are_stored_under_the_name(
    web: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    """Fake FFUF gerçek lab çıktısını (192.0.2.10:18080 URL'leri) döndürür."""
    p = await web.scans.prepare(
        "ffuf",
        ScanRequest(targets=(f"http://{NAME}:18080/",), options={"wordlist": str(wordlist)}),
    )
    await web.scans.execute(p, approved_via="--yes")
    urls = {e.url for e in web.inventory.endpoints()}
    assert f"http://{NAME}:18080/admin" in urls
    assert not any(GOOD in u for u in urls)
    snap = web.diffs.snapshot([p.short_id or ""])
    assert {c.target_key for c in snap.coverage} == {f"http://{NAME}:18080/"}


async def test_rebinding_after_check_cannot_redirect_pinned_tool(
    web: Application, fake_web_tools: Path, wordlist: Path, table: dict[str, list[str]]
) -> None:
    p = await web.scans.prepare(
        "ffuf",
        ScanRequest(targets=(f"http://{NAME}:18080/",), options={"wordlist": str(wordlist)}),
    )
    table[NAME] = [EVIL]  # saldırgan DNS yanıtını kontrolden sonra değiştirdi
    out = await web.scans.execute(p, approved_via="--yes")
    executed = argv_of(fake_web_tools, out.workdir)
    assert EVIL not in " ".join(executed)
    assert f"http://{GOOD}:18080/FUZZ" in executed


# ------------------------------------------------------------------ yeniden kontrol


async def test_whatweb_https_cannot_pin_and_rechecks(
    web: Application, fake_web_tools: Path, table: dict[str, list[str]]
) -> None:
    """WhatWeb SNI ayarlayamaz: https adı sabitlenmez; başlamadan önce yeniden kontrol."""
    p = await web.scans.prepare("whatweb", ScanRequest(targets=(f"https://{NAME}/",)))
    assert p.allowed and p.spec.url_pins == ()
    assert f"https://{NAME}/" in p.spec.argv
    assert any("yeniden kontrol" in w for w in p.warnings)
    table[NAME] = [EVIL]
    with pytest.raises(ScopeViolationError, match="Tarama başlatılmadı"):
        await web.scans.execute(p, approved_via="--yes")
    workdir = web.layout.scan_dir(p.short_id or "")
    assert not list(workdir.glob("*.argv"))  # süreç hiç başlamadı
    scan = next(s for s in web.inventory.history() if s.short_id == p.short_id)
    assert scan.state == "REJECTED"


async def test_whatweb_https_recheck_passes_when_dns_unchanged(
    web: Application, fake_web_tools: Path
) -> None:
    p = await web.scans.prepare("whatweb", ScanRequest(targets=(f"https://{NAME}/",)))
    out = await web.scans.execute(p, approved_via="--yes")
    assert out.state.value == "COMPLETED"


async def test_whatweb_http_is_pinned_with_its_header_format(
    web: Application, fake_web_tools: Path
) -> None:
    p = await web.scans.prepare("whatweb", ScanRequest(targets=(f"http://{NAME}/",)))
    argv = p.spec.argv
    assert f"http://{GOOD}/" in argv
    assert argv[argv.index("--header") + 1] == f"Host:{NAME}"


async def test_ip_targets_are_untouched(web: Application, fake_web_tools: Path) -> None:
    p = await web.scans.prepare("whatweb", ScanRequest(targets=(f"http://{GOOD}:18080/",)))
    assert p.spec.url_pins == () and "--header" not in p.spec.argv
    assert not any("yeniden kontrol" in w for w in p.warnings)
