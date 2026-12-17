"""Ağsız çalıştırma bekçisi (tests/netguard.py) ve Nuclei'nin gerçekten ağsız çalışması.

Bekçi aracı boş bir ağ ad alanında çalıştırır (dışarıya paket çıkamaz) ve her bağlantı/gönderim
denemesini strace ile kaydeder. Loopback dışındaki her deneme testi kırar.

Nuclei için **tek** belgelenmiş istisna: projectdiscovery/cdncheck v1.4.0 paketinin ``init()``
fonksiyonu süreç başlarken koşulsuz olarak ``[2001:4860:4860::8888]:53``'e bir UDP ``connect``
yapar (IPv6 erişimi yoklaması; ``checkIPv6Connectivity``). Hiçbir nuclei bayrağı veya ortam
değişkeni bunu kapatamaz; UDP ``connect`` tek başına paket göndermez. İstisna yalnızca bu adres
ve port için, yalnızca ``connect`` içindir: o sokete veri gönderilirse ya da başka herhangi bir
dış deneme olursa test kırılır.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from orbis.sdk import ScanRequest
from tests.netguard import Attempt, run_offline, unavailable

pytestmark = pytest.mark.integration

REPO = Path(__file__).parents[2]
LEAKY = REPO / "tests" / "fake_tools" / "leaky_tool"
NUCLEI = REPO / "plugins" / "orbis-nuclei"
CDNCHECK_PROBE = ("2001:4860:4860::8888", 53)


def cdncheck_probe(a: Attempt) -> bool:
    return (a.host, a.port) == CDNCHECK_PROBE


@pytest.fixture(autouse=True)
def _offline_available() -> None:
    reason = unavailable()
    if reason is None:
        return
    if os.environ.get("ORBIS_LAB_REQUIRED") == "1":
        pytest.fail(f"Ağsız çalıştırma gerekli ama kullanılamıyor: {reason}")
    pytest.skip(f"Ağsız çalıştırma kullanılamıyor: {reason}")


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("tcp", [("connect", "192.0.2.1", 443)]),
        ("udp", [("sendto", "192.0.2.1", 53)]),
    ],
)
def test_guard_catches_external_attempts(mode: str, expected: list[tuple[str, str, int]]) -> None:
    run = run_offline([str(LEAKY), mode], cwd=REPO)
    assert [(a.call, a.host, a.port) for a in run.external()] == expected


def test_guard_allowance_never_covers_data() -> None:
    """cdncheck yoklamasını taklit edip VERİ gönderen araç, istisnaya rağmen yakalanır."""
    run = run_offline([str(LEAKY), "probe-send"], cwd=REPO)
    caught = run.external(allow=cdncheck_probe)
    assert [(a.call, a.host) for a in caught] == [("sendto", "2001:4860:4860::8888")]
    only_connect = run_offline([str(LEAKY), "probe-only"], cwd=REPO)
    assert only_connect.external(allow=cdncheck_probe) == []
    assert len(only_connect.external()) == 1  # istisnasız: o da yakalanır


def test_guard_ignores_lab_endpoints() -> None:
    run = run_offline([str(LEAKY), "clean"], cwd=REPO)
    assert len(run.attempts) == 2 and run.external() == []


def test_guard_does_not_free_all_of_loopback() -> None:
    """127.0.0.0/8'in tamamı serbest değil: lab dışı port ya da adres dış deneme sayılır."""
    run = run_offline([str(LEAKY), "loopback-other"], cwd=REPO)
    assert {(a.host, a.port) for a in run.external()} == {("127.0.0.1", 9), ("127.0.0.3", 18080)}


def test_nuclei_runs_offline(tmp_path: Path) -> None:
    from tests.integration.conftest import require_tool
    from tests.unit.test_community_plugins import load_adapter

    require_tool("nuclei")
    adapter = load_adapter(NUCLEI, "orbis_nuclei.adapter", "NucleiAdapter")
    workdir, home = tmp_path / "scan", tmp_path / "home"
    workdir.mkdir()
    home.mkdir()
    raw = (
        "-t",
        str(NUCLEI / "lab-templates"),
        "-s",
        "info,low,medium",
        "-etags",
        "intrusive,dos,fuzz,bruteforce,brute-force",
    )
    spec = adapter.build(  # type: ignore[attr-defined]
        ScanRequest(("http://127.0.0.1:18080/",), "custom", raw_args=raw), workdir
    )
    executable = os.environ.get("ORBIS_TOOLS_NUCLEI_EXECUTABLE", "nuclei")
    run = run_offline(
        (executable, *spec.argv[1:]),
        cwd=workdir,
        env={"HOME": str(home), **spec.env_overrides},
        serve=REPO / "lab" / "web-static",
    )
    assert run.returncode == 0, run.stderr[-500:]
    # Nuclei ad alanındaki yerel sunucuya ulaştı ve şablon eşleşti
    assert '"template-id":"orbis-lab-title"' in (workdir / "raw.jsonl").read_text()
    assert run.external(allow=cdncheck_probe) == [], [a.line for a in run.external()]
    others = [a for a in run.attempts if not a.lab]
    assert all(cdncheck_probe(a) and a.call == "connect" for a in others), others
