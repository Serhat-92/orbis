"""Tek seferlik sudo yükseltme akışı (spec 6.7 ayrıcalık modeli)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from aracim.adapters.base import CommandSpec, ScanRequest
from aracim.core.application import Application
from aracim.core.exceptions import PrivilegeError
from aracim.core.models.enums import Risk, ScanState, TestType
from aracim.execution.runner import ExecutionEngine
from aracim.scope.evaluator import ScopeEvaluator
from aracim.scope.rules import RuleAction, RuleKind, ScopeRule
from tests.conftest import FAKE_TOOLS, fake_tool
from tests.unit.test_execution import pid_alive

REQ = ScanRequest(targets=("192.0.2.10",), raw_args=("-sS",))


@pytest.fixture
def fake_sudo(fake_nmap_path: Path) -> Path:
    (fake_nmap_path / "sudo").symlink_to(FAKE_TOOLS / "fake_sudo")
    return fake_nmap_path


@pytest.fixture
def scoped(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    return app


async def test_without_sudo_flag_rejected_with_hint(scoped: Application, fake_sudo: Path) -> None:
    p = await scoped.scans.prepare("nmap", REQ)
    assert not p.allowed and "--sudo" in (p.rejection or "")


async def test_elevated_argv_previewed_and_executed_identically(
    scoped: Application, fake_sudo: Path
) -> None:
    p = await scoped.scans.prepare("nmap", REQ, elevate=True)
    assert p.allowed and p.elevated
    assert p.spec.argv[:3] == ("sudo", "-n", "--")
    assert p.spec.argv[3] == str(fake_sudo / "nmap")  # mutlak yol: secure_path etkisiz
    assert p.explanations[0].token.startswith("sudo -n --")

    outcome = await scoped.scans.execute(p, approved_via="interactive")
    assert outcome.state is ScanState.COMPLETED
    executed = (outcome.workdir / "raw.xml.argv").read_text().split("\x00")
    assert tuple(executed) == p.spec.argv[3:]
    preview = [r for r in scoped.audit.read() if r["event"] == "preview"][-1]
    assert preview["elevated"] is True and preview["argv"][:3] == ["sudo", "-n", "--"]


async def test_elevated_refuses_bulk_approval(scoped: Application, fake_sudo: Path) -> None:
    p = await scoped.scans.prepare("nmap", REQ, elevate=True)
    with pytest.raises(PrivilegeError):
        await scoped.scans.execute(p, approved_via="--yes")


async def test_missing_sudo_credentials(scoped: Application, fake_sudo: Path) -> None:
    (fake_sudo / "deny").write_text("")
    p = await scoped.scans.prepare("nmap", REQ, elevate=True)
    with pytest.raises(PrivilegeError, match="önbellekte"):
        await scoped.scans.execute(p, approved_via="interactive")


async def test_sudo_ignored_when_not_needed(scoped: Application, fake_sudo: Path) -> None:
    p = await scoped.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)), elevate=True)
    assert not p.elevated and p.spec.argv[0] == "nmap"
    assert any("yok sayıldı" in w for w in p.warnings)


async def test_cancel_through_sudo_kills_elevated_group(tmp_path: Path, fake_sudo: Path) -> None:
    rule = ScopeRule(id="r1", action=RuleAction.INCLUDE, kind=RuleKind.IP, value="192.0.2.1")
    d = ScopeEvaluator([rule], resolver=None).evaluate("192.0.2.1", TestType.ACTIVE_DISCOVERY)
    pidfile = tmp_path / "child.pid"
    spec = CommandSpec(
        tool_id="fake",
        argv=("sudo", "-n", "--", fake_tool("forker"), str(pidfile)),
        targets=("192.0.2.1",),
        test_type=TestType.ACTIVE_DISCOVERY,
        outputs=(),
        timeout_s=30,
        risk=Risk.ACTIVE,
        requires_root=True,
    )
    task = asyncio.create_task(ExecutionEngine(grace_s=2).run(spec, [d], tmp_path / "w"))
    for _ in range(100):
        if pidfile.exists() and pidfile.read_text():
            break
        await asyncio.sleep(0.05)
    grandchild = int(pidfile.read_text())
    t0 = time.monotonic()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert time.monotonic() - t0 < 15
    await asyncio.sleep(0.3)
    assert not pid_alive(grandchild)
