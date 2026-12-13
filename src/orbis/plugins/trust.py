"""Güven seviyeleri (spec 6.5): seviye **kaynaktan** belirlenir, manifest beyanından değil.

- platform paketi → ``core``: her zaman yüklenir;
- ``orbis.plugins`` entry point'i, ``verified`` kaydında (ad + sürüm) → ``verified``: tek onaydan
  sonra;
- diğer entry point'ler → ``community``: açık uyarılı onaydan sonra; **onaysız kodu içe
  aktarılmaz**;
- ``orbis plugin dev <dizin>`` → ``local``: yalnızca geliştirici modunda, her yüklemede uyarı.

Onay, dağıtım adı ve **sürümüyle** kaydedilir: paket güncellenirse onay yeniden istenir (T5, T12).
Python plugin'leri platformla aynı süreçte ve aynı yetkiyle çalışır; seviyeler sandbox değildir.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from orbis.core.config import Config

ACK_PREFIX = "plugins.acknowledged."
DEV_PREFIX = "plugins.dev."
_DATA = resources.files("orbis.plugins") / "data" / "verified.yaml"


def normalize_dist(name: str) -> str:
    """PEP 503: ``Orbis_Demo.Plugin`` → ``orbis-demo-plugin``."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _key(name: str) -> str:
    """Yapılandırma anahtarı bileşeni (``[a-z0-9][a-z0-9_-]*``)."""
    slug = re.sub(r"[^a-z0-9_-]+", "-", normalize_dist(name)).strip("-_")
    return slug or "plugin"


def load_verified(text: str | None = None) -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(text if text is not None else _DATA.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {}
    return {normalize_dist(str(k)): v for k, v in data.items() if isinstance(v, dict)}


class TrustStore:
    def __init__(self, config: Config, verified: dict[str, dict[str, Any]] | None = None) -> None:
        self.config = config
        self.verified_registry = load_verified() if verified is None else verified

    # ------------------------------------------------------------------ verified
    def is_verified(self, dist: str, version: str | None) -> bool:
        entry = self.verified_registry.get(normalize_dist(dist))
        if not entry or version is None:
            return False
        return version in [str(v) for v in entry.get("versions", [])]

    # ------------------------------------------------------------------ onay
    def acknowledged_version(self, dist: str) -> str | None:
        return self.config.get(ACK_PREFIX + _key(dist))

    def is_acknowledged(self, dist: str, version: str | None) -> bool:
        ack = self.acknowledged_version(dist)
        return ack is not None and ack == (version or "")

    def acknowledge(self, dist: str, version: str | None) -> None:
        self.config.set(ACK_PREFIX + _key(dist), version or "")

    def revoke(self, dist: str) -> bool:
        return self.config.unset(ACK_PREFIX + _key(dist))

    # ------------------------------------------------------------------ dev (local)
    def dev_paths(self) -> dict[str, Path]:
        return {
            k[len(DEV_PREFIX) :]: Path(v)
            for k, v in self.config.items().items()
            if k.startswith(DEV_PREFIX) and v
        }

    def add_dev(self, path: Path) -> str:
        key = _key(path.resolve().name)
        self.config.set(DEV_PREFIX + key, str(path.resolve()))
        return key

    def remove_dev(self, path_or_key: str) -> bool:
        for key, path in self.dev_paths().items():
            if path_or_key in (key, str(path)) or Path(path_or_key).resolve() == path:
                return self.config.unset(DEV_PREFIX + key)
        return False
