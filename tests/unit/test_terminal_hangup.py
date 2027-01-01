"""Terminal kapanınca (SIGHUP) araç arkada kalmaz: tarama ve workflow iptal edilir, TUI kapanır.
Alt süreç gerçek bir sözde terminalde çalışır; ana uç kapatılınca sinyali çekirdek gönderir."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pty
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml

from orbis.core.application import Application
from orbis.core.models.enums import ScanState, TestType
from orbis.scope.rules import RuleAction
from orbis.workflow.state import RunState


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


def _wait(cond: Callable[[], bool], what: str, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < deadline, f"zaman aşımı: {what}"
        time.sleep(0.05)


# Yeni oturumun denetleyen terminali yapılır, sonra asıl komuta geçilir.
BOOTSTRAP = """
import fcntl, os, signal, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
if sys.argv[1] == "1":
    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # nohup gibi
os.execv(sys.argv[2], sys.argv[2:])
"""


class Terminal:
    """orbis'i denetleyen terminali olan bir süreçte çalıştırır."""

    def __init__(self, *args: str, ignore_hangup: bool = False) -> None:
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))

        code = args if args[0] == "-c" else ("-m", "orbis", *args)
        self.proc = subprocess.Popen(
            [sys.executable, "-c", BOOTSTRAP, str(int(ignore_hangup)), sys.executable, *code],
            stdin=slave,
            stdout=slave,
            stderr=slave,
            start_new_session=True,
            env={**os.environ, "TERM": "xterm-256color"},
        )
        os.close(slave)
        self.output = b""
        self._stop, self._wake = os.pipe()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        import select

        while True:
            ready, _w, _x = select.select([self.master, self._stop], [], [])
            if self._stop in ready:
                return
            try:
                self.output += os.read(self.master, 65536)
            except OSError:
                return

    def send(self, keys: str) -> None:
        os.write(self.master, keys.encode())

    def close(self) -> None:
        """Pencereyi kapat: çekirdek oturuma SIGHUP gönderir."""
        os.write(self._wake, b"x")
        self._reader.join(timeout=10)
        for fd in (self.master, self._stop, self._wake):
            os.close(fd)


@contextlib.contextmanager
def _terminal(tmp_path: Path, *args: str, ignore_hangup: bool = False) -> Iterator[Terminal]:
    t = Terminal(*args, ignore_hangup=ignore_hangup)
    child_file = tmp_path / "child.pid"
    try:
        yield t
    finally:  # hata durumunda süreç bırakma
        if t.proc.poll() is None:
            t.proc.kill()
        t.proc.wait()
        if child_file.exists() and _alive(child := int(child_file.read_text())):
            os.killpg(os.getpgid(child), signal.SIGKILL)


def _tool(t: Terminal, tmp_path: Path) -> tuple[int, int]:
    """(araç süreç grubu, aracın çocuğu); araç başlayana kadar bekler."""
    path = tmp_path / "child.pid"
    _wait(lambda: path.exists() and bool(path.read_text()), f"araç başlamadı: {t.output[-2000:]!r}")
    child = int(path.read_text())
    return os.getpgid(child), child


SCAN = ("scan", "services", "192.0.2.10", "--yes")


def test_closing_terminal_cancels_scan(lab: Application, tmp_path: Path) -> None:
    with _terminal(tmp_path, *SCAN) as t:
        pgid, child = _tool(t, tmp_path)
        t.close()
        assert t.proc.wait(timeout=30) == 4
        _wait(lambda: not _alive(pgid) and not _alive(child), "araç kapanmadı")
    assert lab.inventory.history()[0].state == ScanState.CANCELLED.value


def test_sigterm_and_hangup_together(lab: Application, tmp_path: Path) -> None:
    """Oturum kapatılırken ikisi art arda gelebilir; ikincisi temizliği kesmemeli."""
    with _terminal(tmp_path, *SCAN) as t:
        pgid, child = _tool(t, tmp_path)
        t.proc.send_signal(signal.SIGTERM)
        t.close()
        assert t.proc.wait(timeout=30) == 4
        _wait(lambda: not _alive(pgid) and not _alive(child), "araç kapanmadı")
    assert lab.inventory.history()[0].state == ScanState.CANCELLED.value


def test_nohup_scan_continues(lab: Application, tmp_path: Path) -> None:
    with _terminal(tmp_path, *SCAN, ignore_hangup=True) as t:
        pgid, _child = _tool(t, tmp_path)
        t.close()
        time.sleep(1)
        assert t.proc.poll() is None and _alive(pgid)
        assert lab.inventory.history()[0].state == ScanState.RUNNING.value


def test_closing_terminal_cancels_workflow(lab: Application, tmp_path: Path) -> None:
    wf = tmp_path / "slow.yaml"
    step = {"id": "a", "uses": "nmap", "with": {"targets": "192.0.2.10"}}
    wf.write_text(yaml.safe_dump({"id": "slow", "name": "slow", "version": 1, "steps": [step]}))
    with _terminal(tmp_path, "workflow", "run", str(wf), "--yes", "--non-interactive") as t:
        pgid, child = _tool(t, tmp_path)
        t.close()
        assert t.proc.wait(timeout=30) == 4
        _wait(lambda: not _alive(pgid) and not _alive(child), "araç kapanmadı")
    assert lab.workflow_runs.list()[-1].status is RunState.CANCELLED


def test_closing_terminal_exits_idle_tui(lab: Application, tmp_path: Path) -> None:
    with _terminal(tmp_path, "tui") as t:
        _wait(lambda: b"orbis" in t.output, "TUI açılmadı")
        time.sleep(0.5)  # ilk çizim bitsin
        t.close()
        t.proc.wait(timeout=30)


TUI_SCAN = """
from orbis.core.application import Application
from orbis.tui.app import OrbisApp

application = Application()
tui = OrbisApp(application)
tui.call_later(
    tui.launch_scan, lambda: application.actions.prepare_scan("nmap", ["192.0.2.10"])
)
tui.run()
application.close()
"""


def test_closing_terminal_cancels_scan_in_tui(lab: Application, tmp_path: Path) -> None:
    child_file = tmp_path / "child.pid"
    with _terminal(tmp_path, "-c", TUI_SCAN) as t:

        def approved() -> bool:
            if not child_file.exists() and lab.inventory.history():
                t.send("y")  # önizleme onayı
                time.sleep(0.2)
            return child_file.exists()

        _wait(approved, "TUI'de tarama başlamadı")
        pgid, child = _tool(t, tmp_path)
        t.close()
        t.proc.wait(timeout=30)
        _wait(lambda: not _alive(pgid) and not _alive(child), "araç kapanmadı")
    assert lab.inventory.history()[0].state == ScanState.CANCELLED.value
