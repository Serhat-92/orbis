"""``aracim doctor``: araç ve plugin sağlık kontrolleri (spec 5.8)."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from enum import StrEnum

from aracim.core.config import Config
from aracim.core.exceptions import ToolNotFoundError
from aracim.execution.process import is_root, minimal_env
from aracim.execution.runner import ExecutionEngine
from aracim.plugins.manifest import Manifest, version_satisfies


class Health(StrEnum):
    OK = "ok"
    WARN = "warn"
    MISS = "miss"
    FAIL = "fail"


@dataclass(frozen=True)
class HealthReport:
    tool_id: str
    executable: str
    found: bool
    version: str | None
    supported: bool | None
    message: str
    install_hints: dict[str, str]
    status: Health = Health.OK
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def usable(self) -> bool:
        """Öneri motoru için: araç kurulu ve beklenen araç mı?"""
        return self.status in (Health.OK, Health.WARN)


def _has_raw_socket_capability(path: str) -> bool:
    """Linux dosya yetenekleri (cap_net_raw) tanımlı mı? (yaklaşık kontrol)"""
    getxattr = getattr(os, "getxattr", None)
    if getxattr is None:
        return False
    try:
        return bool(getxattr(path, "security.capability"))
    except OSError:
        return False


async def check_tool(
    manifest: Manifest,
    engine: ExecutionEngine | None = None,
    *,
    executable: str | None = None,
    config: Config | None = None,
) -> HealthReport:
    engine = engine or ExecutionEngine()
    exe = executable or manifest.tool.executable
    hints = manifest.tool.install_hints
    try:
        _rc, out = await engine.probe([exe, *manifest.tool.version_command])
    except ToolNotFoundError:
        return HealthReport(
            manifest.id,
            exe,
            False,
            None,
            None,
            "kurulu değil",
            hints,
            Health.MISS,
            (f"Kurulum ipucu: aracim kb tool {manifest.id}",),
        )

    m = re.search(manifest.tool.version_regex, out)
    if not m:
        first = next((ln.strip() for ln in out.splitlines() if ln.strip()), "(çıktı yok)")
        return HealthReport(
            manifest.id,
            exe,
            True,
            None,
            None,
            "beklenmeyen sürüm çıktısı — farklı bir program olabilir veya çalışmıyor",
            hints,
            Health.FAIL,
            (
                f"'{exe}' bulundu ama {manifest.name} gibi davranmıyor "
                "(ör. Python 'httpx' CLI ≠ ProjectDiscovery httpx).",
                f"Çıktı: {first[:160]}",
                "Doğru aracı kurup gerekirse: "
                f"aracim config set tools.{manifest.id}.executable <ad>",
            ),
        )

    version = m.group(1)
    supported = version_satisfies(version, manifest.tool.supported_versions)
    status = Health.OK
    notes: list[str] = []
    message = "hazır"
    if not supported:
        status = Health.WARN
        message = f"desteklenmeyen sürüm (beklenen {manifest.tool.supported_versions})"
    if not manifest.structured_output:
        status = Health.WARN
        notes.append("Yapılandırılmış çıktı yok; metin parser kullanılıyor (text-fallback)")
    if manifest.requires_wordlist:
        cfg = config or Config()
        missing = [p for p in ("fast", "standard", "deep") if not _wordlist_ok(cfg, p)]
        if missing:
            status = Health.WARN
            notes.append(
                f"Wordlist bulunamadı ({', '.join(missing)}): "
                "aracim config set wordlists.web.<profil> <yol> veya SecLists kurun"
            )
    if manifest.requires_root_for and not is_root():
        path = shutil.which(exe, path=minimal_env().get("PATH")) or exe
        if not _has_raw_socket_capability(path):
            notes.append(
                f"Ham soket yetkisi yok: {', '.join(manifest.requires_root_for)} için --sudo "
                "veya setcap cap_net_raw,cap_net_admin+eip gerekir "
                "(varsayılan profiller etkilenmez)"
            )
    return HealthReport(
        manifest.id, exe, True, version, supported, message, hints, status, tuple(notes)
    )


def _wordlist_ok(cfg: Config, profile: str) -> bool:
    path = cfg.wordlist(profile)
    return path is not None and path.is_file() and os.access(path, os.R_OK)
