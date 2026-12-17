"""Yayımlanmış şemalar (docs/schemas) anlık görüntülerine göre yalnızca büyür.

Manifest girdidir (plugin yazar), rapor ve CLI çıktıları çıktıdır (dış betik okur); kurallar
yöne göre ``tests/compat/surface.py:schema_breaks``'te."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.compat.surface import schema_breaks, snapshot_or_update

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
FILES = sorted(p.name for p in SCHEMAS.glob("*.json"))


def test_every_published_schema_is_frozen() -> None:
    assert "report-v1.json" in FILES and "plugin-manifest-v1.json" in FILES
    assert len([f for f in FILES if f.startswith("cli-")]) == 8


@pytest.mark.parametrize("name", FILES)
def test_schema_only_grows(name: str) -> None:
    current = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    frozen = snapshot_or_update(f"schemas/{name}", current)
    direction = "input" if name.startswith("plugin-manifest") else "output"
    assert schema_breaks(frozen, current, direction=direction) == []
