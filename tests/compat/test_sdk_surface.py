"""``orbis.sdk`` yüzeyi (plugin_api "1"): ``__all__``, imzalar, enum üyeleri, sabitler.

Altın kopya: ``snapshots/sdk-surface.json``. Ekleme serbest; silme ve değiştirme kırar."""

from __future__ import annotations

from tests.compat.surface import sdk_breaks, sdk_surface, snapshot_or_update


def test_sdk_surface_only_grows() -> None:
    current = sdk_surface()
    frozen = snapshot_or_update("sdk-surface.json", current)
    assert sdk_breaks(frozen, current) == []
