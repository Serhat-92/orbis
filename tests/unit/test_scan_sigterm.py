"""SIGTERM alan tek tarama, Ctrl+C ile aynı yoldan iptal olur: araç süreç grubuyla kapanır, kayıt
``CANCELLED`` olur (öncesinde araç yetim kalıyor, kayıt ``RUNNING``'de takılıyordu)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from orbis.core.application import Application
from orbis.core.models.enums import ScanState, TestType
from orbis.execution.signals import cancel_on_sigterm
from orbis.scope.rules import RuleAction
from orbis.tui.actions.scan import PreviewScreen, ScanRunScreen
from orbis.tui.app import OrbisApp
from tests.tui_support import wait_until


@pytest.fixture
def lab(app: Application, fake_nmap_path: Path, tmp_path: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    (fake_nmap_path / "nmap-sleep").write_text("60")
    (fake_nmap_path / "nmap-fork").write_text(str(tmp_path / "child.pid"))
    return app


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _wait_gone(pid: int) -> None:
    deadline = time.monotonic() + 10
    while _alive(pid):
        assert time.monotonic() < deadline, f"süreç {pid} hâlâ yaşıyor"
        time.sleep(0.05)


def _child(tmp_path: Path) -> int | None:
    path = tmp_path / "child.pid"
    text = path.read_text() if path.exists() else ""
    return int(text) if text else None


@contextlib.contextmanager
def _slow_scan(tmp_path: Path, *flags: str) -> Iterator[tuple[subprocess.Popen[str], int, int]]:
    """Alt süreçte ``orbis scan services … --yes``: (orbis, araç süreç grubu, aracın çocuğu)."""
    proc = subprocess.Popen(
        [sys.executable, "-m", "orbis", *flags, "scan", "services", "192.0.2.10", "--yes"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    pgid = None
    try:
        deadline = time.monotonic() + 30
        while (child := _child(tmp_path)) is None:
            assert proc.poll() is None and time.monotonic() < deadline, "tarama başlamadı"
            time.sleep(0.05)
        pgid = os.getpgid(child)
        assert pgid not in (os.getpgid(0), proc.pid)
        yield proc, pgid, child
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate()
        if pgid is not None:  # hata durumunda sahte aracı arkada bırakma
            with contextlib.suppress(ProcessLookupError):
                os.killpg(pgid, signal.SIGKILL)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_signal_cancels_scan_and_kills_tool(
    lab: Application, tmp_path: Path, sig: signal.Signals
) -> None:
    with _slow_scan(tmp_path) as (proc, pgid, child):
        proc.send_signal(sig)
        _out, err = proc.communicate(timeout=30)
        assert proc.returncode == 4, err  # spec 6.3: kullanıcı iptali
        assert "Traceback" not in err
        assert "İptal edildi" in err
        _wait_gone(pgid)
        _wait_gone(child)
    [scan] = lab.inventory.history()
    assert (scan.state, scan.failure_reason) == (ScanState.CANCELLED.value, "cancelled")
    assert scan.tool_version == "7.95"  # sahte araç
    events = [json.loads(x)["event"] for x in lab.layout.audit_log.read_text().splitlines()]
    assert events.count("scan.cancelled") == 1


def test_sigterm_with_json_keeps_stdout_empty(lab: Application, tmp_path: Path) -> None:
    with _slow_scan(tmp_path, "--json") as (proc, pgid, _child_pid):
        proc.send_signal(signal.SIGTERM)
        out, _err = proc.communicate(timeout=30)
        assert (proc.returncode, out) == (4, "")
        _wait_gone(pgid)


async def test_sigterm_in_tui_cancels_scan(lab: Application, tmp_path: Path) -> None:
    tui = OrbisApp(lab)
    async with tui.run_test(size=(120, 40)) as pilot:
        tui.launch_scan(lambda: lab.actions.prepare_scan("nmap", ["192.0.2.10"]))
        await wait_until(tui, pilot, lambda: isinstance(tui.screen, PreviewScreen), "tarama")
        await pilot.press("y")
        await wait_until(tui, pilot, lambda: _child(tmp_path) is not None, "tarama")
        run = tui.screen
        assert isinstance(run, ScanRunScreen)
        os.kill(os.getpid(), signal.SIGTERM)
        await wait_until(tui, pilot, lambda: run.finished, "tarama")
        assert run.cancelled and tui.is_running
    child = _child(tmp_path)
    assert child is not None
    _wait_gone(child)
    assert lab.inventory.history()[0].state == ScanState.CANCELLED.value


def test_repeated_sigterm_does_not_interrupt_cleanup() -> None:
    """Sabırsız ikinci sinyal, aracın kapatılmasını yarıda kesmemeli."""
    steps: list[str] = []

    async def job() -> None:
        with cancel_on_sigterm():
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                os.kill(os.getpid(), signal.SIGTERM)
                await asyncio.sleep(0.1)
                steps.append("temizlendi")
                raise

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(job())
    assert steps == ["temizlendi"]


def test_handler_is_removed_afterwards() -> None:
    async def job() -> None:
        with cancel_on_sigterm():
            assert signal.getsignal(signal.SIGTERM) is not before
        assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL

    before = signal.getsignal(signal.SIGTERM)
    asyncio.run(job())
