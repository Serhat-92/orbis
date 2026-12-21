"""deep profilinin NSE seçimi, kurulu nmap'in kendi ifade değerlendirmesiyle (ağ yok).

``nmap --script-help "<ifade>"`` eşleşen betikleri listeler ve tarama yapmaz; ağsız ad alanında
(``unshare -rn``) çalıştırılır. CI'daki ``integration`` işi nmap'i dağıtım paketinden kurar.
Desteklenen en eski nmap sürümü (manifest: >=7.90) burada sınanmaz: CI tek sürüm kurar.
"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from orbis.adapters.nmap.nse import NSE_PROFILE_EXPRESSION

pytestmark = pytest.mark.integration


def _selected() -> set[str]:
    if shutil.which("nmap") is None or shutil.which("unshare") is None:
        pytest.skip("nmap ya da unshare yok")
    out = subprocess.run(
        ["unshare", "-rn", "nmap", "--script-help", NSE_PROFILE_EXPRESSION],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if out.returncode != 0 and "unshare" in out.stderr:
        pytest.skip("ağsız ad alanı açılamadı: " + out.stderr.strip()[:120])
    assert out.returncode == 0, out.stderr
    return {
        line.strip() for line in out.stdout.splitlines() if line.strip().replace("-", "").isalnum()
    }


def test_deep_expression_excludes_external_and_broadcast_scripts() -> None:
    selected = _selected()
    assert "http-open-proxy" not in selected
    assert "socks-open-proxy" not in selected
    assert not any(name.startswith("broadcast-") for name in selected)
    assert "http-title" in selected  # varsayılan küme gerçekten seçiliyor
    assert len(selected) > 50
