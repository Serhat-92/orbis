"""Güven seviyeleri (spec 6.5): seviye **kaynaktan** belirlenir, manifest beyanından değil.

- platform paketi → ``core``: her zaman yüklenir;
- ``orbis.plugins`` entry point'i, ``verified`` kaydında (ad + sürüm) → ``verified``: tek onaydan
  sonra;
- diğer entry point'ler → ``community``: açık uyarılı onaydan sonra; **onaysız kodu içe
  aktarılmaz**;
- ``orbis plugin dev <dizin>`` → ``local``: yalnızca geliştirici modunda, her yüklemede uyarı.

Onay, dağıtım adı ve **sürümüyle** kaydedilir: paket güncellenirse onay yeniden istenir (T5, T12).

``verified`` kaydı (ADR-012) incelenen her sürümün kurulu dosyalarının özetini (``files_sha256``)
tutar. Yüklemede kurulu dağıtımın ``.py``/``.yaml`` dosyaları özetlenir ve kayıtla karşılaştırılır
(ağ yok). Özet yoksa ya da uyuşmazsa plugin ``community`` muamelesi görür; uyuşmazlıkta onay,
dosya özetine bağlanarak yeniden istenir (aynı sürüm numaralı farklı derleme ya da kurulumdan
sonra değiştirilmiş dosyalar).
Python plugin'leri platformla aynı süreçte ve aynı yetkiyle çalışır; seviyeler sandbox değildir.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from importlib import resources
from importlib.metadata import Distribution
from pathlib import Path
from typing import Any, Literal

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


DIGEST_SUFFIXES = (".py", ".yaml", ".yml")


def files_digest(dist: Distribution) -> str | None:
    """Kurulu dağıtımın ``.py``/``.yaml`` dosyalarının sıralı, birleşik SHA-256 özeti (ADR-012).

    Her dosya için ``<RECORD'daki göreli yol>\\0<sha256>\\n``; yola göre sıralı. ``__pycache__``
    alınmaz. Dosya listesi okunamazsa ``None``."""
    files = dist.files
    if files is None:
        return None
    lines: list[str] = []
    for f in sorted(files, key=lambda p: p.as_posix()):
        posix = f.as_posix()
        if not posix.endswith(DIGEST_SUFFIXES) or "__pycache__" in posix:
            continue
        try:
            data = Path(str(dist.locate_file(f))).read_bytes()
        except OSError:
            return None
        lines.append(f"{posix}\0{hashlib.sha256(data).hexdigest()}\n")
    return hashlib.sha256("".join(lines).encode()).hexdigest()


Status = Literal["verified", "unlisted", "no-digest", "mismatch"]


@dataclass(frozen=True)
class Verification:
    """``verified`` kaydına göre bir kurulumun durumu."""

    status: Status
    digest: str | None = None
    entry: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.status == "verified"

    @property
    def ack_token(self) -> str | None:
        """Uyuşmazlıkta onay bu kuruluma (dosya özeti) bağlanır."""
        return f"files:{self.digest[:16]}" if self.status == "mismatch" and self.digest else None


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
    def verified_entry(self, dist: str, version: str | None) -> dict[str, Any] | None:
        """Kayıttaki sürüm girdisi. Eski liste biçimi (``versions: ["1.0"]``) özet taşımaz: boş
        girdi döner (doğrulanamaz)."""
        entry = self.verified_registry.get(normalize_dist(dist))
        if not entry or version is None:
            return None
        versions = entry.get("versions", {})
        if isinstance(versions, dict):
            item = versions.get(version, versions.get(str(version)))
            return dict(item) if isinstance(item, dict) else None
        return {} if version in [str(v) for v in versions] else None

    def verify(
        self, dist: str, version: str | None, installed: Distribution | None
    ) -> Verification:
        entry = self.verified_entry(dist, version)
        if entry is None:
            return Verification("unlisted")
        expected = entry.get("files_sha256")
        if not expected or installed is None:
            return Verification("no-digest", entry=entry)
        digest = files_digest(installed)
        if digest is not None and digest == str(expected).lower():
            return Verification("verified", digest, entry)
        return Verification("mismatch", digest, entry)

    def is_verified(
        self, dist: str, version: str | None, installed: Distribution | None = None
    ) -> bool:
        return self.verify(dist, version, installed).ok

    # ------------------------------------------------------------------ onay
    def acknowledged_version(self, dist: str) -> str | None:
        return self.config.get(ACK_PREFIX + _key(dist))

    @staticmethod
    def _ack_value(version: str | None, token: str | None) -> str:
        return (version or "") + (f"+{token}" if token else "")

    def is_acknowledged(self, dist: str, version: str | None, token: str | None = None) -> bool:
        ack = self.acknowledged_version(dist)
        return ack is not None and ack == self._ack_value(version, token)

    def acknowledge(self, dist: str, version: str | None, token: str | None = None) -> None:
        self.config.set(ACK_PREFIX + _key(dist), self._ack_value(version, token))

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
