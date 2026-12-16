"""Çıkış kodları ve ``E####`` hata kodları: anlam değişmez, kod silinmez; yeni kod eklenebilir."""

from __future__ import annotations

from pathlib import Path

import yaml

from orbis.cli.exit_codes import ExitCode
from tests.compat.surface import snapshot_or_update

ERRORS = Path(__file__).parents[2] / "src" / "orbis" / "knowledge" / "data" / "errors.yaml"


def test_exit_codes_only_grow() -> None:
    current = {c.name: int(c) for c in ExitCode}
    frozen = snapshot_or_update("exit-codes.json", current)
    changed = {k: (v, current.get(k)) for k, v in frozen.items() if current.get(k) != v}
    assert changed == {}, f"çıkış kodu silindi ya da değeri değişti: {changed}"
    assert len(set(current.values())) == len(current)  # bir değer iki anlama gelmez


def test_error_codes_only_grow() -> None:
    current = sorted(yaml.safe_load(ERRORS.read_text(encoding="utf-8")))
    frozen = snapshot_or_update("error-codes.json", current)
    assert sorted(set(frozen) - set(current)) == []
