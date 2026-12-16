"""Sağlık denetimi ağa çıkmaz (dnsx: her çağrıda dış adrese UDP connect yapan araç).

Ağsız ad alanında (tests/netguard.py) **sıfırdan** (önbellek yok, ısıtma yok) sağlık denetimi
çalıştırılır; ``strace`` hiçbir dış bağlantı denemesi görmemelidir. Kontrol: aynı sahte araç
doğrudan çalıştırılınca deneme görülür, yani bekçi bu davranışı yakalayabilir."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from tests.netguard import run_offline, unavailable

pytestmark = pytest.mark.integration

REPO = Path(__file__).parents[2]
PROBE = ("2001:4860:4860::8888", 53)

# Gerçek dnsx'in başlangıç davranışı: [2001:4860:4860::8888]:53'e UDP connect (veri yok).
FAKE_DNSX = (
    b"#!/bin/sh\n"
    b": <<'GOBUILDINFO'\n\xff Go buildinf:\nmod\tgithub.com/projectdiscovery/dnsx\tv1.3.1\th1:x\nGOBUILDINFO\n"
    + b'python3 -c "import socket; s=socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)\n'
    b"try: s.connect(('2001:4860:4860::8888', 53))\n"
    b'except OSError: pass"\n'
    b"echo 'Current Version: 1.3.1' >&2\n"
)

HEALTH = """
import asyncio, json, sys
from orbis.adapters.dnsx.adapter import DnsxAdapter
from orbis.plugins.health import check_tool
r = asyncio.run(check_tool(DnsxAdapter().manifest))
print(json.dumps({"status": r.status.value, "version": r.version, "notes": list(r.notes)}))
"""


@pytest.fixture(autouse=True)
def _offline() -> None:
    reason = unavailable()
    if reason:
        pytest.skip(reason)


def _env(tmp: Path, path: str) -> dict[str, str]:
    return {
        "PATH": path,
        "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)]),
        "HOME": str(tmp),
        "ORBIS_HOME": str(tmp / "data"),
        "ORBIS_CONFIG_HOME": str(tmp / "config"),
    }


def test_fake_dnsx_reproduces_the_probe(tmp_path: Path) -> None:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "dnsx").write_bytes(FAKE_DNSX)
    (bindir / "dnsx").chmod(0o755)
    run = run_offline(
        [str(bindir / "dnsx"), "-version"],
        cwd=tmp_path,
        env=_env(tmp_path, f"{bindir}:/usr/bin:/bin"),
    )
    assert [(a.host, a.port) for a in run.external()] == [PROBE]


def test_health_check_from_scratch_makes_no_connection(tmp_path: Path) -> None:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "dnsx").write_bytes(FAKE_DNSX)
    (bindir / "dnsx").chmod(0o755)
    run = run_offline(
        [sys.executable, "-c", HEALTH], cwd=tmp_path, env=_env(tmp_path, f"{bindir}:/usr/bin:/bin")
    )
    assert run.returncode == 0, run.stderr
    assert '"version": "1.3.1"' in run.stdout
    assert run.external() == [], run.external()


def test_real_dnsx_health_check_makes_no_connection(tmp_path: Path) -> None:
    """Kurulu gerçek dnsx (varsa): sağlık denetimi bağlantı denemesi yapmaz."""
    real = shutil.which("dnsx")
    if real is None:
        pytest.skip("dnsx kurulu değil")
    path = os.pathsep.join([str(Path(real).parent), "/usr/bin", "/bin"])
    run = run_offline([sys.executable, "-c", HEALTH], cwd=tmp_path, env=_env(tmp_path, path))
    assert run.returncode == 0, run.stderr
    assert run.external() == [], run.external()
