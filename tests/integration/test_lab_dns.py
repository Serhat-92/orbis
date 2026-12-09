"""Lab DNS (CoreDNS, 127.0.0.1:15353) ile DNS farkında kapsam ve aday akışı — gerçek araçlarla.

198.51.100.x yalnızca DNS yanıtlarında yer alır; bu adreslere hiçbir paket gönderilmez:
ağ taraması kapsam kararıyla reddedilir ve Execution Engine'e hiç ulaşmaz (sayaçla doğrulanır).
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from orbis.adapters.base import CommandSpec, ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import ScopeViolationError
from orbis.core.models.enums import TestType
from orbis.execution.runner import ExecResult, ExecutionEngine
from orbis.scope.evaluator import ScopeDecision
from orbis.scope.resolver import DnsResolver
from orbis.scope.rules import RuleAction, RuleKind
from orbis.storage.tables import Hostname
from tests.integration.conftest import LAB_HOST, LAB_PORTS, LAB_WEB_PORT, require_tool

pytestmark = pytest.mark.integration
OUT_OF_SCOPE = "198.51.100.7"


class CountingEngine(ExecutionEngine):
    """Gerçek motor; her başlatılan süreci ve hedeflerini kaydeder."""

    def __init__(self) -> None:
        super().__init__()
        self.started: list[tuple[str, ...]] = []

    async def run(  # type: ignore[override]
        self,
        spec: CommandSpec,
        decisions: Sequence[ScopeDecision],
        workdir: Path,
        on_line: Any = None,
        on_spawn: Any = None,
    ) -> ExecResult:
        # Workflow yürütücüsü on_spawn ile süreç grubu kimliğini alır; aynen iletilir.
        self.started.append(spec.argv)
        return await super().run(spec, decisions, workdir, on_line, on_spawn)


@pytest.fixture
def lab_dns() -> str:
    dns = os.environ.get("ORBIS_LAB_DNS")
    if not dns:
        if os.environ.get("ORBIS_LAB_REQUIRED") == "1":
            pytest.fail("ORBIS_LAB_DNS tanımlı değil")
        pytest.skip("Lab DNS kullanılamıyor (ORBIS_LAB_DNS)")
    assert dns.startswith("127.0.0.1:"), "lab çözücüsü yalnızca 127.0.0.1 olabilir"
    if DnsResolver(dns).resolve("web.lab.example").addresses != ("127.0.0.1",):
        pytest.fail(f"Lab DNS beklenen yanıtı vermiyor: {dns}")
    return dns


@pytest.fixture
def engine() -> CountingEngine:
    return CountingEngine()


@pytest.fixture
def dns_app(
    isolated_home: Path, lab_url: str, lab_dns: str, engine: CountingEngine
) -> Iterator[Application]:
    from orbis.core.config import Config

    cfg = Config()
    cfg.set("dns.resolver", lab_dns)  # sistem çözücüsüne dokunulmaz
    app = Application(config=cfg, engine=engine)
    assert isinstance(app._resolver, DnsResolver)
    app.workspaces.init("lab-dns")
    app.scope.add_rule(
        app.scope.build_rule(
            "*.lab.example", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    app.scope.add_rule(app.scope.build_rule(LAB_HOST, RuleAction.INCLUDE, kind=RuleKind.IP))
    app.scope.add_rule(app.scope.build_rule(LAB_PORTS, RuleAction.INCLUDE, kind=RuleKind.PORT))
    yield app
    app.close()


async def test_out_of_scope_resolution_never_reaches_engine(
    dns_app: Application, engine: CountingEngine
) -> None:
    """Kapsam içi ad (*.lab.example) kapsam DIŞI IP'ye çözümlenir → ağ taraması reddedilir."""
    p = await dns_app.scans.prepare(
        "nmap", ScanRequest(targets=("ext.lab.example",), options={"ports": str(LAB_WEB_PORT)})
    )
    assert not p.allowed
    assert OUT_OF_SCOPE in (p.rejection or "") and "resolved-address-out-of-scope" in (
        p.rejection or ""
    )
    with pytest.raises(ScopeViolationError):
        await dns_app.scans.execute(p, approved_via="--yes")
    assert engine.started == []  # hiçbir süreç başlatılmadı → 198.51.100.7'ye paket yok


async def test_dnsx_resolves_links_and_flags(dns_app: Application, engine: CountingEngine) -> None:
    require_tool("dnsx")
    names = (
        "web.lab.example",
        "ext.lab.example",
        "alias.lab.example",
        "saas.lab.example",
        "missing.lab.example",
        "a.wild.lab.example",
        "b.wild.lab.example",
    )
    p = await dns_app.scans.prepare("dnsx", ScanRequest(targets=names))
    assert p.allowed, p.rejection
    assert p.spec.argv[p.spec.argv.index("-r") + 1] == dns_app.config.get("dns.resolver")
    out = await dns_app.scans.execute(p, approved_via="--yes")
    assert out.parse_status.value == "OK"
    # Yalnızca dnsx başlatıldı ve yalnızca lab çözücüsüne soruldu
    assert len(engine.started) == 1 and engine.started[0][0].endswith("dnsx")
    assert OUT_OF_SCOPE not in " ".join(engine.started[0])

    with dns_app.db.session() as s:
        hn = {h.name: h for h in s.scalars(select(Hostname))}
        web = hn["web.lab.example"]
        assert {r.host.ip for r in web.resolutions} == {LAB_HOST}
        assert hn["saas.lab.example"].cname_chain == ["svc.partner.example"]
        assert hn["missing.lab.example"].last_rcode == "NXDOMAIN"
        assert hn["a.wild.lab.example"].wildcard is True

    cands = dns_app.candidates.list()
    assert OUT_OF_SCOPE in {c.value for c in cands.items}
    assert "a.wild.lab.example" not in {c.value for c in cands.items}


async def test_in_scope_name_scanned_and_linked(
    dns_app: Application, engine: CountingEngine
) -> None:
    require_tool("nmap")
    p = await dns_app.scans.prepare(
        "nmap", ScanRequest(targets=("web.lab.example",), options={"ports": str(LAB_WEB_PORT)})
    )
    assert p.allowed, p.rejection
    # IP sabitleme: nmap adı değil, lab çözücüsüyle doğrulanan IP'yi tarar (TOCTOU yok)
    assert p.pins == {"web.lab.example": (LAB_HOST,)}
    assert p.spec.targets == (LAB_HOST,) and "web.lab.example" not in p.spec.argv
    out = await dns_app.scans.execute(p, approved_via="--yes")
    assert out.state.value == "COMPLETED"
    view = dns_app.inventory.show(LAB_HOST)
    assert LAB_WEB_PORT in {s.port for s in view.services}
    assert "web.lab.example" in (view.host.hostnames or [])


async def test_web_tool_pinned_to_lab_ip_and_stored_by_name(
    dns_app: Application, engine: CountingEngine
) -> None:
    """R13: FFUF ve WhatWeb adı kendileri çözmez; lab çözücüsüyle doğrulanan IP'ye bağlanır,
    ad Host başlığıyla gider. Sonuçlar ad üzerinden saklanır."""
    require_tool("ffuf")
    require_tool("whatweb")
    url = f"http://web.lab.example:{LAB_WEB_PORT}/"
    wordlist = str(Path(__file__).parents[2] / "lab" / "wordlist-small.txt")
    for tool, opts in (("ffuf", {"wordlist": wordlist}), ("whatweb", {})):
        p = await dns_app.scans.prepare(tool, ScanRequest(targets=(url,), options=opts))
        assert p.allowed, p.rejection
        assert p.spec.url_pins == (
            (f"http://{LAB_HOST}:{LAB_WEB_PORT}", f"http://web.lab.example:{LAB_WEB_PORT}"),
        )
        out = await dns_app.scans.execute(p, approved_via="--yes")
        assert out.state.value == "COMPLETED"
        # Başlatılan süreç adı değil doğrulanan IP'yi hedefledi
        joined = " ".join(engine.started[-1])
        assert f"http://{LAB_HOST}:{LAB_WEB_PORT}/" in joined
        assert f"web.lab.example:{LAB_WEB_PORT}" in joined  # yalnızca Host başlığında
    urls = {e.url for e in dns_app.inventory.endpoints()}
    assert f"http://web.lab.example:{LAB_WEB_PORT}/admin" in urls
    assert not any(LAB_HOST in u for u in urls)


async def test_dns_recon_template_lists_candidates_without_scanning(
    dns_app: Application, engine: CountingEngine
) -> None:
    """dns-recon şablonu: DNSx yalnızca lab çözücüsüne sorar; kapsam dışı IP'ye çözümlenen ad
    aday listesine düşer, hiçbir tarama yapılmaz ve 198.51.100.x'e hiçbir süreç başlamaz."""
    require_tool("dnsx")
    from orbis.core.services.workflow_executor import SilentUI
    from orbis.workflow.loader import load_workflow
    from orbis.workflow.state import RunState
    from orbis.workflow.templates import templates_dir

    src = templates_dir() / "dns-recon.yaml"
    run = await dns_app.workflow_executor(SilentUI()).start(
        load_workflow(src), src, {"name": "ext.lab.example"}
    )
    assert run.status is RunState.COMPLETED, [(t.label, t.status, t.reason) for t in run.tasks]
    assert len(engine.started) == 1 and engine.started[0][0].endswith("dnsx")
    assert OUT_OF_SCOPE not in " ".join(engine.started[0])
    assert OUT_OF_SCOPE in {c.value for c in dns_app.candidates.list().items}
