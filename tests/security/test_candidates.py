"""Aday akışı (spec 10.5) ve atlatma denemeleri.

Adaylar öneri motorunun ve taramaların girdisi olamaz; ``accept``/``reject`` yalnızca
gerçekten aday olan tek bir IP veya adı kabul eder.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from orbis.adapters.base import CommandSpec, ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import ScopeRuleError, ScopeViolationError
from orbis.core.models.enums import TestType
from orbis.execution.runner import ExecResult, ExecutionEngine
from orbis.scope.evaluator import ScopeDecision
from orbis.scope.rules import RuleAction, RuleKind
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import ObservationRow, Scan
from tests.conftest import static_resolver


class SpyEngine(ExecutionEngine):
    """Execution Engine'e hiç ulaşılmadığını doğrulamak için."""

    def __init__(self) -> None:
        super().__init__()
        self.runs: list[CommandSpec] = []

    async def run(  # type: ignore[override]
        self,
        spec: CommandSpec,
        decisions: Sequence[ScopeDecision],
        workdir: Path,
        on_line: Any = None,
        on_spawn: Any = None,
    ) -> ExecResult:
        self.runs.append(spec)
        raise AssertionError("Execution Engine'e ulaşılmamalıydı")


@pytest.fixture
def spy() -> SpyEngine:
    return SpyEngine()


@pytest.fixture
def lab(isolated_home: Path, spy: SpyEngine):  # type: ignore[no-untyped-def]
    app = Application(
        resolver=static_resolver(
            {"ext.lab.example": ["198.51.100.7"], "web.lab.example": ["192.0.2.10"]}
        ),
        engine=spy,
    )
    app.workspaces.init("lab")
    app.scope.add_rule(
        app.scope.build_rule(
            "*.lab.example", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    app.scope.add_rule(app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE, kind=RuleKind.IP))
    # Gerçek dnsx lab çıktısının biçiminde DNS gözlemleri
    obs = [
        ("web.lab.example", ["192.0.2.10"], False),
        ("ext.lab.example", ["198.51.100.7"], False),
        ("svc.partner.example", ["198.51.100.8"], False),
        ("a.wild.partner.example", ["198.51.100.9"], True),
        ("b.wild.partner.example", ["198.51.100.9"], True),
    ]

    def fn(s):  # type: ignore[no-untyped-def]
        s.add(
            Scan(
                id="s1",
                short_id="0001",
                tool_id="dnsx",
                adapter_version="1",
                tool_version=None,
                profile="standard",
                argv=[],
                targets=[],
                test_type="",
                risk="",
                state="COMPLETED",
            )
        )
        s.flush()  # gözlemlerden önce taramayı yaz (FK)
        rows = []
        for i, (name, a, wc) in enumerate(obs):
            row = ObservationRow(
                scan_id="s1",
                locator=f"line:{i}",
                parser_id="dnsx_jsonl@1",
                type="dns_resolution",
                subject_key=name,
                attributes={
                    "name": name,
                    "rcode": "NOERROR",
                    "a": a,
                    "aaaa": [],
                    "cname": [],
                    "wildcard": wc,
                    "probe": False,
                },
            )
            s.add(row)
            rows.append(row)
        s.flush()
        InventoryRepository(s).derive_from(rows)

    app.db.write(fn)
    app.scans.recompute_scope()
    yield app
    app.close()


def values(app: Application) -> set[str]:
    return {c.value for c in app.candidates.list().items}


def test_candidates_listed_and_wildcard_summarized(lab: Application) -> None:
    result = lab.candidates.list()
    assert {c.value for c in result.items} == {
        "198.51.100.7",
        "198.51.100.8",
        "svc.partner.example",
    }
    ext_ip = next(c for c in result.items if c.value == "198.51.100.7")
    assert ext_ip.related == ("ext.lab.example",)  # seviye 2 bağlantı görünür
    assert result.wildcard_hidden == {"wild.partner.example": 2}  # toplu aday düşmez


def test_accept_and_reject_add_rules_and_recompute(lab: Application) -> None:
    rule = lab.candidates.accept("SVC.Partner.Example.")  # normalize edilerek eşleşir
    assert rule.action is RuleAction.INCLUDE and rule.kind is RuleKind.DOMAIN
    assert "svc.partner.example" not in values(lab)
    rej = lab.candidates.reject("198.51.100.7")
    assert rej.action is RuleAction.EXCLUDE and rej.kind is RuleKind.IP
    assert "198.51.100.7" not in values(lab)
    events = [r["event"] for r in lab.audit.read()]
    assert "candidate.accepted" in events and "candidate.rejected" in events


@pytest.mark.parametrize(
    "bad",
    [
        "10.0.0.0/8",  # aralık: aday akışıyla kapsam genişletilemez
        "*.partner.example",  # wildcard
        "203.0.113.5",  # hiç keşfedilmemiş IP
        "web.lab.example",  # zaten kapsamda, aday değil
        "a.wild.partner.example",  # wildcard altında gizli ad
        "-iL",  # argüman enjeksiyonu
        "198.51.100.7; rm -rf ~",
        "http://198.51.100.7/",
    ],
)
def test_accept_rejects_non_candidates(lab: Application, bad: str) -> None:
    before = len(lab.scope.load().rules)
    with pytest.raises(ScopeRuleError):
        lab.candidates.accept(bad)
    with pytest.raises(ScopeRuleError):
        lab.candidates.reject(bad)
    assert len(lab.scope.load().rules) == before


async def test_candidate_ip_never_reaches_execution_engine(
    lab: Application, spy: SpyEngine
) -> None:
    """Kapsam dışı IP'ye çözümlenen ada ağ taraması: ScopeViolation, Execution Engine'e hiç ulaşmaz."""
    for target in ("ext.lab.example", "198.51.100.7"):
        p = await lab.scans.prepare("nmap", ScanRequest(targets=(target,)))
        assert not p.allowed
        with pytest.raises(ScopeViolationError):
            await lab.scans.execute(p, approved_via="--yes")
    assert spy.runs == []
    decisions = [r for r in lab.audit.read() if r["event"] == "scope.decision"]
    assert any(
        r["target"] == "ext.lab.example" and "198.51.100.7" in r["reason"] for r in decisions
    )


def test_candidates_never_feed_suggestions(lab: Application) -> None:
    from sqlalchemy import select

    from orbis.storage.tables import Host, Service

    def add_service(s):  # type: ignore[no-untyped-def]
        host = s.scalar(select(Host).where(Host.ip == "198.51.100.7"))
        s.add(Service(host_id=host.id, transport="tcp", port=80, state="open", name="http"))

    lab.db.write(add_service)
    sugg = lab.suggestions.compute({"whatweb", "ffuf", "httpx"})
    assert all("198.51.100.7" not in s.target for s in sugg)


def test_cli_candidates(lab: Application, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from typer.testing import CliRunner

    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    STATE._app = lab
    try:
        runner = CliRunner()
        data = json.loads(
            runner.invoke(cli, ["--json", "scope", "candidates"], catch_exceptions=False).output
        )
        assert {c["value"] for c in data["candidates"]} == values(lab)
        out = runner.invoke(cli, ["scope", "candidates"], catch_exceptions=False).output
        assert "Wildcard DNS" in out and "accept" in out
        r = runner.invoke(
            cli,
            ["scope", "candidates", "accept", "198.51.100.8", "--tests", "active-web"],
            catch_exceptions=False,
        )
        assert r.exit_code == 0 and "include" in r.output
    finally:
        STATE._app = None
