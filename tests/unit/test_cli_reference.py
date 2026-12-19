"""CLI başvurusu güncel mi (Faz 7 dal 8)?

``docs/cli-reference.md`` ve ``docs/en/cli-reference.md`` komut ağacından üretilir. Bir komut,
seçenek ya da yardım metni değişip belge yeniden üretilmezse bu test kırılır. Düzeltme:

    python scripts/cli_reference.py --lang tr
    python scripts/cli_reference.py --lang en

Yardım metinleri modül yüklenirken çevrildiği için her dil ayrı süreçte üretilir.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_cli_reference_is_up_to_date(lang: str, tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ORBIS_")}
    # Kullanıcının config'i ve verisi okunmaz; çıktı ortamdan bağımsız olmalı.
    env |= {"ORBIS_CONFIG_HOME": str(tmp_path / "config"), "ORBIS_HOME": str(tmp_path / "data")}
    result = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "cli_reference.py"), "--lang", lang, "--check"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_every_command_is_in_the_reference() -> None:
    text = (REPO / "docs" / "en" / "cli-reference.md").read_text(encoding="utf-8")
    for command in ("orbis scan run", "orbis scope add", "orbis report generate", "orbis replay"):
        assert f"`{command}`" in text, command
