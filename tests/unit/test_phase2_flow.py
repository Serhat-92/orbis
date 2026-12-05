"""Faz 2 bitti tanımı: Nmap → öneri → FFUF + WhatWeb tek workspace'te, aynı varlık ağacında."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from aracim.adapters.base import ScanRequest
from aracim.core.application import Application
from aracim.core.exceptions import ExecutionError, InputError
from aracim.core.models.enums import ParseStatus, ScanState, TestType
from aracim.scope.rules import RuleAction
from tests.conftest import FIXTURES


@pytest.fixture
def scoped(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    return app


async def available(app: Application) -> set[str]:
    return {k for k, h in (await app.health()).items() if h.usable}


async def test_nmap_suggest_ffuf_whatweb_same_tree(
    scoped: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    a = scoped
    p = await a.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    await a.scans.execute(p, approved_via="--yes")

    sugg = a.suggestions.compute(await available(a))
    web = "http://192.0.2.10:18080/"  # gerçek lab Nmap çıktısındaki nginx servisi
    targets = {(s.adapter, s.target) for s in sugg}
    assert ("whatweb", web) in targets
    assert ("ffuf", web) in targets
    assert not any(s.adapter in ("httpx", "gobuster") for s in sugg)  # yalnızca alternatif

    for s in sugg:
        if s.target != web:
            continue
        opts = {"wordlist": str(wordlist)} if s.adapter == "ffuf" else {}
        prep = await a.scans.prepare(
            s.adapter, ScanRequest(targets=(s.target,), profile=s.profile, options=opts)
        )
        assert prep.allowed, prep.rejection
        out = await a.scans.execute(prep, approved_via="--yes")
        assert out.state is ScanState.COMPLETED
        executed = (
            (out.workdir / next(o.path for o in prep.spec.outputs).name)
            .with_suffix(next(o.path for o in prep.spec.outputs).suffix + ".argv")
            .read_text()
            .split("\x00")
        )
        assert tuple(executed[1:]) == prep.spec.argv[1:]  # önizlenen = çalıştırılan

    view = a.inventory.show("192.0.2.10")
    http = next(s for s in view.services if s.port == 18080)
    paths = {e.path: e for e in view.endpoints[http.id]}
    assert {"/", "/admin", "/backup", "/robots.txt"} <= set(paths)
    techs = {t.name: t.version for t in paths["/"].technologies}
    assert techs == {"nginx": "1.27.5"}
    tools = {src.tool_id for src in view.service_sources[http.id]}
    assert {"nmap", "ffuf", "whatweb"} <= tools  # tek servis, birden çok kaynak

    # Kapsanan kontroller artık önerilmez
    again = {(s.adapter, s.target) for s in a.suggestions.compute(await available(a))}
    assert ("ffuf", web) not in again
    assert ("whatweb", web) not in again


async def test_web_scan_out_of_scope_rejected(scoped: Application, fake_web_tools: Path) -> None:
    p = await scoped.scans.prepare("whatweb", ScanRequest(targets=("http://203.0.113.5/",)))
    assert not p.allowed


async def test_port_rule_applies_to_web(scoped: Application, fake_web_tools: Path) -> None:
    scoped.scope.add_rule(scoped.scope.build_rule("80,443", RuleAction.INCLUDE))
    ok = await scoped.scans.prepare("whatweb", ScanRequest(targets=("http://192.0.2.10/",)))
    bad = await scoped.scans.prepare("whatweb", ScanRequest(targets=("http://192.0.2.10:8080/",)))
    assert (
        ok.allowed and not bad.allowed and bad.rejection and "ports-out-of-scope" in bad.rejection
    )


async def test_wordlist_resolution(
    scoped: Application, fake_web_tools: Path, wordlist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from aracim.core import config as cfgmod

    monkeypatch.setattr(cfgmod, "SECLISTS_DIRS", ())
    with pytest.raises(InputError, match="Wordlist"):
        await scoped.scans.prepare("ffuf", ScanRequest(targets=("http://192.0.2.10/",)))
    scoped.config.set("wordlists.web.fast", str(wordlist))
    p = await scoped.scans.prepare(
        "ffuf", ScanRequest(targets=("http://192.0.2.10/",), profile="fast")
    )
    assert str(wordlist.resolve()) in p.spec.argv
    with pytest.raises(InputError):
        await scoped.scans.prepare(
            "ffuf", ScanRequest(targets=("http://192.0.2.10/",), options={"wordlist": "/etc"})
        )


async def test_authorization_header_masked_in_audit(
    scoped: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    req = ScanRequest(
        targets=("http://192.0.2.10/",),
        options={"wordlist": str(wordlist)},
        raw_args=("-H", "Authorization: Bearer s3cr3t-token"),
    )
    p = await scoped.scans.prepare("ffuf", req)
    await scoped.scans.execute(p, approved_via="--yes")
    audit = scoped.audit.path.read_text()
    assert "s3cr3t-token" not in audit and "REDACTED" in audit


async def test_import_nmap(scoped: Application, tmp_path: Path) -> None:
    src = FIXTURES / "synthetic/nmap/7.95/basic_services.xml"
    out = scoped.scans.import_file("nmap", src)
    assert out.parse_status is ParseStatus.OK
    scan = scoped.inventory.history()[0]
    assert scan.origin == "import" and scan.state == "COMPLETED"
    assert (out.workdir / "raw.xml").read_bytes() == src.read_bytes()
    assert {h.ip for h in scoped.inventory.hosts()} == {"192.0.2.10", "192.0.2.11"}
    with scoped.db.session() as s:
        from sqlalchemy import select

        from aracim.storage.tables import Coverage

        cov = s.scalars(select(Coverage)).all()
    assert {c.target_key for c in cov} == {"192.0.2.10", "192.0.2.11"}
    assert all(c.domain.startswith("ports:1,3-4") for c in cov)
    rec = [r for r in scoped.audit.read() if r["event"] == "import"]
    assert rec and rec[0]["parse_status"] == "OK"


async def test_import_marks_out_of_scope_hosts_as_candidates(app: Application) -> None:
    app.scope.add_rule(app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE))
    app.scans.import_file("nmap", FIXTURES / "synthetic/nmap/7.95/basic_services.xml")
    status = {h.ip: h.scope_status for h in app.inventory.hosts()}
    assert status == {"192.0.2.10": "in_scope", "192.0.2.11": "candidate"}
    # Adaylar hiçbir zaman öneri girdisi olmaz
    sugg = app.suggestions.compute({"whatweb", "ffuf", "httpx"})
    assert all("192.0.2.11" not in s.target for s in sugg)


def test_import_validation(app: Application, tmp_path: Path) -> None:
    with pytest.raises(ExecutionError):
        app.scans.import_file("nmap", tmp_path / "missing.xml")
    with pytest.raises(ExecutionError):
        app.scans.import_file("nmap", tmp_path)


def test_suggest_runs_without_event_loop(scoped: Application) -> None:
    assert asyncio.run(available(scoped)) is not None
