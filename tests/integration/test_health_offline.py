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


# ------------------------------------------------------------------ tüm adaptörler
# Kayıtlı her adaptör (çekirdek, topluluk plugin'leri, şablon, SDK örneği). Glob ile bulunur:
# yeni bir plugin eklenince otomatik kapsanır.
MANIFESTS = sorted(
    [
        *REPO.glob("src/orbis/adapters/*/manifest.yaml"),
        *REPO.glob("plugins/*/src/*/manifest.yaml"),
        *REPO.glob("templates/plugin/src/*/manifest.yaml"),
        *REPO.glob("tests/fixtures/plugins/*/src/*/manifest.yaml"),
    ]
)
CHECK = """
import asyncio, json, sys
from pathlib import Path
from orbis.plugins.health import check_tool
from orbis.plugins.manifest import load_manifest
r = asyncio.run(check_tool(load_manifest(Path(sys.argv[1]))))
print(json.dumps({"status": r.status.value, "version": r.version, "message": r.message}))
"""


def test_every_registered_adapter_is_covered() -> None:
    from orbis.plugins.manager import BUILTIN

    ids = {p.parent.name for p in MANIFESTS}
    assert {f.id for f in BUILTIN} <= ids  # type: ignore[attr-defined]
    assert {"orbis_nuclei", "orbis_subfinder", "orbis_mytool", "orbis_sdk_whatweb"} <= ids


@pytest.mark.parametrize("manifest", MANIFESTS, ids=lambda p: p.parent.name)
def test_health_check_of_every_adapter_makes_no_connection(tmp_path: Path, manifest: Path) -> None:
    """Sıfırdan (önbellek yok; yeni HOME ve orbis dizinleri) sağlık denetimi, makinede kurulu
    gerçek araçla (PATH; ~/go/bin dahil) ağsız ad alanında hiçbir dış bağlantı denemez. Araç
    kurulu değilse denetim "kurulu değil" döner; o da bağlantısızdır."""
    go_bin = Path.home() / "go" / "bin"
    path = os.pathsep.join(
        [*([str(go_bin)] if go_bin.is_dir() else []), os.environ.get("PATH", "/usr/bin:/bin")]
    )
    run = run_offline(
        [sys.executable, "-c", CHECK, str(manifest)], cwd=tmp_path, env=_env(tmp_path, path)
    )
    assert run.returncode == 0, run.stderr
    assert run.external() == [], (manifest.parent.name, run.stdout, run.external())
