"""Replay ağ kullanmaz (Faz 7 dal 3 kabulü): ``replay``, ``replay diff`` ve ``replay apply`` boş bir
ağ ad alanında çalışır; ``strace`` dışarıya hiçbir bağlantı denemesi görmez (tests/netguard.py).

Entegrasyon işinde çalışır: GitHub koşucusunda ayrıcalıksız user namespace bu işte açılır
(.github/workflows/ci.yml). Lab'a da istek gitmez; hedef yalnızca saklanan ham çıktıdır."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import FIXTURES
from tests.netguard import run_offline, unavailable

pytestmark = pytest.mark.integration

REPO = Path(__file__).parents[2]
REPLAY = REPO / "tests" / "fixtures" / "replay"
NMAP = FIXTURES / "synthetic/nmap/7.95/basic_services.xml"


def test_replay_flow_makes_no_network_attempt(tmp_path: Path) -> None:
    """Ağsız ad alanında (tests/netguard.py): import, replay, diff, apply; dışarıya hiçbir
    bağlantı denemesi yok."""
    reason = unavailable()
    if reason:
        pytest.skip(reason)
    env = {
        "ORBIS_HOME": str(tmp_path / "data"),
        "ORBIS_CONFIG_HOME": str(tmp_path / "config"),
        "ORBIS_LANG": "tr",
        "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)]),
        "HOME": str(tmp_path),
    }
    # ``unshare -rn`` süreci ad alanında root'a eşler; orbis root'u reddeder (T11): ad alanı
    # içi root gerçek yetki değildir, bu yüzden bayrakla izin verilir.
    driver = [sys.executable, str(REPLAY / "orbis_with_v2.py"), "--i-know-what-i-am-doing"]
    # Hazırlık (init + import) ağ bekçisi dışında: import kapsam için ad çözer (replay'den
    # bağımsız, mevcut davranış). Bekçi altında yalnızca replay adımları çalışır.
    for step in (["init", "lab", "--accept-terms"], ["import", "nmap", str(NMAP)]):
        prep = subprocess.run(
            [*driver[:2], *step],
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            check=False,
        )
        assert prep.returncode == 0, prep.stderr
    for step in (
        ["replay", "0001", "--parser", "nmap_xml@2"],
        ["replay", "diff", "0001"],
        ["replay", "apply", "0001", "P-0001", "--yes"],
    ):
        run = run_offline([*driver, *step], cwd=tmp_path, env=env)
        assert run.returncode == 0, (step, run.stdout, run.stderr)
        assert run.external() == [], (step, run.external())
