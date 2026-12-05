"""Execution Engine: sahte araçlarla süreç yönetimi (spec 17.4)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import time
from pathlib import Path

import pytest

from aracim.adapters.base import CommandSpec
from aracim.core.exceptions import (
    IllegalStateTransitionError,
    ScopeViolationError,
    ToolNotFoundError,
)
from aracim.core.models.enums import Risk, ScanState, TestType
from aracim.execution.lifecycle import Lifecycle
from aracim.execution.runner import ExecutionEngine
from aracim.scope.evaluator import ScopeEvaluator
from aracim.scope.rules import RuleAction, RuleKind, ScopeRule
from tests.conftest import fake_tool

TARGET = "192.0.2.1"
RULE = ScopeRule(id="r1", action=RuleAction.INCLUDE, kind=RuleKind.IP, value=TARGET)


def allowed_decision():  # type: ignore[no-untyped-def]
    return ScopeEvaluator([RULE], resolver=None).evaluate(TARGET, TestType.ACTIVE_DISCOVERY)


def spec(*argv: str, timeout: int = 10) -> CommandSpec:
    return CommandSpec(
        tool_id="fake",
        argv=tuple(argv),
        targets=(TARGET,),
        test_type=TestType.ACTIVE_DISCOVERY,
        outputs=(),
        timeout_s=timeout,
        risk=Risk.ACTIVE_LIGHT,
        requires_root=False,
    )


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # Zombi süreçler "canlı" sayılmaz
    with contextlib.suppress(OSError):
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat.split(")")[-1].split()[0] != "Z"
    return True


async def test_requires_decision(tmp_path: Path) -> None:
    eng = ExecutionEngine()
    with pytest.raises(ScopeViolationError):
        await eng.run(spec(fake_tool("exit_codes"), "0"), [], tmp_path)
    denied = ScopeEvaluator([], resolver=None).evaluate(TARGET, TestType.ACTIVE_DISCOVERY)
    with pytest.raises(ScopeViolationError):
        await eng.run(spec(fake_tool("exit_codes"), "0"), [denied], tmp_path)


async def test_decision_test_type_must_match(tmp_path: Path) -> None:
    web = ScopeEvaluator([RULE], resolver=None).evaluate(TARGET, TestType.ACTIVE_WEB)
    with pytest.raises(ScopeViolationError):
        await ExecutionEngine().run(spec(fake_tool("exit_codes"), "0"), [web], tmp_path)


async def test_exit_codes(tmp_path: Path) -> None:
    r = await ExecutionEngine().run(
        spec(fake_tool("exit_codes"), "3"), [allowed_decision()], tmp_path
    )
    assert r.state is ScanState.COMPLETED and r.exit_code == 3
    assert (tmp_path / "stdout.log").read_bytes() == b"bye\n"


async def test_argv_passed_verbatim_without_shell(tmp_path: Path) -> None:
    nasty = "; rm -rf ~ $(id) `id` | cat"
    r = await ExecutionEngine().run(
        spec(fake_tool("echo_args"), nasty, "--", TARGET), [allowed_decision()], tmp_path
    )
    assert r.state is ScanState.COMPLETED
    assert json.loads((tmp_path / "stdout.log").read_text()) == [nasty, "--", TARGET]


async def test_timeout(tmp_path: Path) -> None:
    t0 = time.monotonic()
    r = await ExecutionEngine(grace_s=1).run(
        spec(fake_tool("sleeper"), "30", timeout=1), [allowed_decision()], tmp_path
    )
    assert r.state is ScanState.TIMEOUT
    assert time.monotonic() - t0 < 5


async def test_sigterm_ignorer_gets_killed(tmp_path: Path) -> None:
    t0 = time.monotonic()
    r = await ExecutionEngine(grace_s=1).run(
        spec(fake_tool("sigterm_ignorer"), timeout=1), [allowed_decision()], tmp_path
    )
    assert r.state is ScanState.TIMEOUT
    assert time.monotonic() - t0 < 6


async def test_cancel_kills_whole_group(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"
    eng = ExecutionEngine(grace_s=1)
    task = asyncio.create_task(
        eng.run(spec(fake_tool("forker"), str(pidfile)), [allowed_decision()], tmp_path / "w")
    )
    for _ in range(100):
        if pidfile.exists() and pidfile.read_text():
            break
        await asyncio.sleep(0.05)
    child = int(pidfile.read_text())
    assert pid_alive(child)
    t0 = time.monotonic()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert time.monotonic() - t0 < 15  # Faz 1 bitti tanımı
    await asyncio.sleep(0.2)
    assert not pid_alive(child)


async def test_orphan_children_cleaned_after_leader_exit(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"
    r = await ExecutionEngine(grace_s=1).run(
        spec(fake_tool("forker_quick_exit"), str(pidfile)), [allowed_decision()], tmp_path / "w"
    )
    assert r.state is ScanState.COMPLETED
    await asyncio.sleep(0.2)
    assert not pid_alive(int(pidfile.read_text()))


async def test_output_limit(tmp_path: Path) -> None:
    r = await ExecutionEngine(output_limit=64 * 1024, grace_s=1).run(
        spec(fake_tool("flooder")), [allowed_decision()], tmp_path
    )
    assert r.state is ScanState.FAILED and r.failure_reason == "output_limit"
    assert (tmp_path / "stdout.log").stat().st_size <= 64 * 1024


async def test_lines_are_sanitized_but_raw_kept(tmp_path: Path) -> None:
    lines: list[str] = []
    await ExecutionEngine().run(
        spec(fake_tool("ansi_emitter")),
        [allowed_decision()],
        tmp_path,
        on_line=lambda _s, line: lines.append(line),
    )
    assert lines == ["red normal"]
    assert b"\x1b]0;pwned" in (tmp_path / "stdout.log").read_bytes()  # ham kanıt değişmez


async def test_bad_encoding(tmp_path: Path) -> None:
    lines: list[str] = []
    await ExecutionEngine().run(
        spec(fake_tool("bad_encoding")),
        [allowed_decision()],
        tmp_path,
        on_line=lambda _s, line: lines.append(line),
    )
    assert lines == ["ok �� bad"]


async def test_missing_tool(tmp_path: Path) -> None:
    with pytest.raises(ToolNotFoundError):
        await ExecutionEngine().run(
            spec("definitely-not-a-tool-xyz"), [allowed_decision()], tmp_path
        )


async def test_minimal_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_TOKEN", "hunter2")
    script = tmp_path / "envdump"
    script.write_text("#!/usr/bin/env python3\nimport os\nprint(sorted(os.environ))\n")
    script.chmod(0o755)
    await ExecutionEngine().run(spec(str(script)), [allowed_decision()], tmp_path / "w")
    assert "SECRET_TOKEN" not in (tmp_path / "w" / "stdout.log").read_text()


def test_lifecycle() -> None:
    lc = Lifecycle()
    for s in (
        ScanState.VALIDATING,
        ScanState.AWAITING_APPROVAL,
        ScanState.READY,
        ScanState.RUNNING,
        ScanState.COMPLETED,
    ):
        lc.to(s)
    assert lc.state.is_terminal
    with pytest.raises(IllegalStateTransitionError):
        lc.to(ScanState.RUNNING)
    lc2 = Lifecycle()
    with pytest.raises(IllegalStateTransitionError):
        lc2.to(ScanState.RUNNING)  # doğrulama ve onay atlanamaz
