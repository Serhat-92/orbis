"""Beş aracın lab'a karşı gerçek çalıştırılması ve Faz 2 uçtan uca akışı."""

from __future__ import annotations

import json

import pytest
from jsonschema import Draft202012Validator

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ParseStatus
from tests.integration.conftest import (
    LAB_DIR,
    LAB_HOST,
    LAB_PORTS,
    LAB_WEB_PORT,
    require_tool,
    run_scan,
)
from tests.unit.test_report_formats import SCHEMA_FILE, assert_inert

pytestmark = pytest.mark.integration


async def test_scope_blocks_non_lab_ports(lab_app: Application) -> None:
    """Platform, lab dışındaki bir porta yönelik taramayı başlatmadan reddeder."""
    p = await lab_app.scans.prepare(
        "nmap", ScanRequest(targets=(LAB_HOST,), options={"ports": "22"})
    )
    assert not p.allowed and "ports-out-of-scope" in (p.rejection or "")
    p = await lab_app.scans.prepare("nmap", ScanRequest(targets=(LAB_HOST,)))  # top-ports
    assert not p.allowed


async def test_nmap_discovers_lab_services(lab_app: Application) -> None:
    require_tool("nmap")
    out = await run_scan(lab_app, "nmap", LAB_HOST, ports=LAB_PORTS)
    assert out.parse_status is ParseStatus.OK
    ports = {s.port for s in lab_app.inventory.show(LAB_HOST).services}
    assert LAB_WEB_PORT in ports


async def test_gobuster_finds_known_paths(lab_app: Application, lab_url: str) -> None:
    require_tool("gobuster")
    await run_scan(lab_app, "gobuster", lab_url)
    paths = {e.path: e.status_code for e in lab_app.inventory.endpoints()}
    assert {"/admin", "/backup", "/robots.txt"} <= set(paths)
    assert "/secret" not in paths


async def test_ffuf_finds_admin(lab_app: Application, lab_url: str) -> None:
    require_tool("ffuf")
    out = await run_scan(lab_app, "ffuf", lab_url)
    assert out.parse_status is ParseStatus.OK
    paths = {e.path: e for e in lab_app.inventory.endpoints()}
    assert "/admin" in paths and paths["/admin"].redirect_to.endswith("/admin/")  # type: ignore[union-attr]
    assert "/backup" in paths


async def test_whatweb_detects_nginx(lab_app: Application, lab_url: str) -> None:
    require_tool("whatweb")
    out = await run_scan(lab_app, "whatweb", lab_url)
    assert out.parse_status is ParseStatus.OK
    assert "nginx" in {t.name for t in lab_app.inventory.technologies()}


async def test_httpx_projectdiscovery(lab_app: Application, lab_url: str) -> None:
    require_tool("httpx")
    health = (await lab_app.health())["httpx"]
    if not health.usable:
        pytest.skip(f"PATH'teki httpx ProjectDiscovery değil: {health.message}")
    out = await run_scan(lab_app, "httpx", lab_url)
    assert out.parse_status is ParseStatus.OK
    ep = next(e for e in lab_app.inventory.endpoints() if e.path == "/")
    assert ep.status_code == 200 and ep.title
    assert "nginx" in {t.name for t in lab_app.inventory.technologies()}


async def test_phase2_flow_nmap_suggest_ffuf_whatweb(lab_app: Application) -> None:
    """Faz 2 bitti tanımı (gerçek araçlarla): Nmap → öneri → FFUF + WhatWeb, tek varlık ağacı."""
    for tool in ("nmap", "ffuf", "whatweb"):
        require_tool(tool)
    await run_scan(lab_app, "nmap", LAB_HOST, ports=LAB_PORTS)
    available = {k for k, h in (await lab_app.health()).items() if h.usable}
    suggestions = lab_app.suggestions.compute(available)
    target = f"http://{LAB_HOST}:{LAB_WEB_PORT}/"
    chosen = {s.adapter: s for s in suggestions if s.target == target}
    assert {"ffuf", "whatweb"} <= set(chosen), suggestions
    for adapter in ("whatweb", "ffuf"):
        await run_scan(lab_app, adapter, chosen[adapter].target)

    view = lab_app.inventory.show(LAB_HOST)
    web = next(s for s in view.services if s.port == LAB_WEB_PORT)
    endpoints = {e.path: e for e in view.endpoints[web.id]}
    assert "/admin" in endpoints and "/" in endpoints
    assert "nginx" in {t.name for t in endpoints["/"].technologies}
    tools = {src.tool_id for src in view.service_sources[web.id]}
    assert {"nmap", "ffuf", "whatweb"} <= tools
    left = {(s.adapter, s.target) for s in lab_app.suggestions.compute(available)}
    assert ("ffuf", target) not in left and ("whatweb", target) not in left

    report = lab_app.reports.generate("md", "lab").path.read_text()
    assert "### D-" in report and "**Kanıt:** `scans/" in report and "**Komut:** `" in report

    # Faz 5: aynı gerçek workspace'ten HTML ve JSON (tarayıcıda açılabilir, etkin içerik yok).
    html = lab_app.reports.generate("html", "lab").path.read_text()
    assert_inert(html)
    assert 'href="../scans/' in html and "Content-Security-Policy" in html
    data = json.loads(lab_app.reports.generate("json", "lab").path.read_text())
    Draft202012Validator(json.loads(SCHEMA_FILE.read_text())).validate(data)
    assert data["discoveries"] and all(d["evidence"]["sha256"] for d in data["discoveries"])


async def test_authorization_masked_with_real_ffuf(lab_app: Application, lab_url: str) -> None:
    require_tool("ffuf")
    await run_scan(lab_app, "ffuf", lab_url, raw_args=("-H", "Authorization: Bearer lab-s3cr3t"))
    report = lab_app.reports.generate("md", "mask").path.read_text()
    html = lab_app.reports.generate("html", "mask").path.read_text()
    js = lab_app.reports.generate("json", "mask").path.read_text()
    audit = lab_app.audit.path.read_text()
    for text in (report, html, js, audit):
        assert "lab-s3cr3t" not in text and "REDACTED" in text


async def test_narrow_rescan_is_unverified_with_real_nmap(lab_app: Application) -> None:
    """Faz 3 bitti tanımı (gerçek nmap): dar ikinci tarama kapsamadığı servisi UNVERIFIED
    gösterir, hiçbir koşulda REMOVED göstermez."""
    require_tool("nmap")
    from orbis.intelligence.diff import DiffStatus

    first = await run_scan(lab_app, "nmap", LAB_HOST, ports=LAB_PORTS)
    second = await run_scan(lab_app, "nmap", LAB_HOST, ports=str(LAB_WEB_PORT))
    entries = {
        e.key: e.status for e in lab_app.diffs.compare([first.short_id], [second.short_id]).entries
    }
    assert entries[f"{LAB_HOST}:tcp/12222"] is DiffStatus.UNVERIFIED
    assert entries[f"{LAB_HOST}:tcp/{LAB_WEB_PORT}"] is DiffStatus.UNCHANGED
    assert DiffStatus.REMOVED not in entries.values()


async def test_rate_limited_path_makes_ffuf_coverage_partial(
    lab_app: Application, lab_url: str
) -> None:
    """R5: lab'da /slow her zaman 429 döndürür. Gerçek FFUF 0 ile çıkar; tarama ``partial``
    coverage kaydeder ve 429 bir endpoint olarak envantere girmez."""
    require_tool("ffuf")
    out = await run_scan(lab_app, "ffuf", lab_url, wordlist=str(LAB_DIR / "wordlist-ratelimit.txt"))
    assert out.parse_status is ParseStatus.OK
    paths = {e.path for e in lab_app.inventory.endpoints()}
    assert {"/admin", "/robots.txt"} <= paths and "/slow" not in paths
    snap = lab_app.diffs.snapshot([out.short_id])
    assert {c.result for c in snap.coverage} == {"partial"}
