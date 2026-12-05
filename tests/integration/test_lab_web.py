"""Laboratuvara karşı gerçek web araçları (yalnızca 127.0.0.1)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from aracim.adapters.base import ScanRequest
from aracim.core.application import Application
from aracim.core.models.enums import ScanState, TestType
from aracim.scope.rules import RuleAction

LAB = Path(__file__).parents[2] / "lab"
pytestmark = pytest.mark.integration


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def lab_url() -> Iterator[str]:
    env = os.environ.get("ARACIM_LAB_URL")
    if env:
        yield env if env.endswith("/") else env + "/"
        return
    port = _free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            str(port),
            "--bind",
            "127.0.0.1",
            "-d",
            str(LAB / "web-static"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        yield f"http://127.0.0.1:{port}/"
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture
def lab_app(app: Application, lab_url: str) -> Application:
    host = urlsplit(lab_url).hostname or "127.0.0.1"
    app.scope.add_rule(
        app.scope.build_rule(
            host, RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    app.config.set("wordlists.web.standard", str(LAB / "wordlist-small.txt"))
    return app


async def _run(app: Application, tool: str, target: str, **opts: object) -> None:
    p = await app.scans.prepare(tool, ScanRequest(targets=(target,), options=opts))
    assert p.allowed, p.rejection
    out = await app.scans.execute(p, approved_via="--yes")
    assert out.state is ScanState.COMPLETED, out


@pytest.mark.skipif(shutil.which("gobuster") is None, reason="gobuster kurulu değil")
async def test_gobuster_finds_known_paths(lab_app: Application, lab_url: str) -> None:
    await _run(lab_app, "gobuster", lab_url)
    paths = {e.path for e in lab_app.inventory.endpoints()}
    assert {"/admin", "/backup", "/robots.txt"} <= paths
    assert "/secret" not in paths


@pytest.mark.skipif(shutil.which("ffuf") is None, reason="ffuf kurulu değil")
async def test_ffuf_finds_admin(lab_app: Application, lab_url: str) -> None:
    await _run(lab_app, "ffuf", lab_url)
    assert "/admin" in {e.path for e in lab_app.inventory.endpoints()}


@pytest.mark.skipif(shutil.which("whatweb") is None, reason="whatweb kurulu değil")
async def test_whatweb_detects_server(lab_app: Application, lab_url: str) -> None:
    await _run(lab_app, "whatweb", lab_url)
    assert lab_app.inventory.technologies()


@pytest.mark.skipif(
    shutil.which("nmap") is None or shutil.which("gobuster") is None, reason="nmap/gobuster yok"
)
async def test_nmap_then_suggestion_then_gobuster(lab_app: Application, lab_url: str) -> None:
    port = urlsplit(lab_url).port or 80
    await _run(lab_app, "nmap", "127.0.0.1", ports=str(port))
    available = {k for k, h in (await lab_app.health()).items() if h.usable}
    sugg = lab_app.suggestions.compute(available)
    dirs = next(s for s in sugg if s.adapter in ("ffuf", "gobuster"))
    await _run(lab_app, dirs.adapter, dirs.target)
    view = lab_app.inventory.show("127.0.0.1")
    svc = next(s for s in view.services if s.port == port)
    assert "/admin" in {e.path for e in view.endpoints[svc.id]}
