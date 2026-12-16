"""``orbis doctor``: araç ve plugin sağlık kontrolleri (spec 5.8)."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from enum import StrEnum

from orbis.core.config import Config
from orbis.core.exceptions import ToolNotFoundError
from orbis.execution.offline import go_build_version, netns_available
from orbis.execution.process import is_root, minimal_env
from orbis.execution.runner import ExecutionEngine
from orbis.i18n import _
from orbis.plugins.manifest import Manifest, version_satisfies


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
    not_found = HealthReport(
        manifest.id,
        exe,
        False,
        None,
        None,
        _("kurulu değil"),
        hints,
        Health.MISS,
        (f"Kurulum ipucu: orbis kb tool {manifest.id}",),
    )
    path = shutil.which(exe, path=minimal_env().get("PATH"))
    if path is None:
        return not_found
    notes0: list[str] = []
    version: str | None = None
    out = ""

    def unknown(reason: str) -> HealthReport:
        return HealthReport(
            manifest.id,
            exe,
            True,
            None,
            None,
            _("sürüm bilinmiyor"),
            hints,
            Health.WARN,
            (reason,),
        )

    if manifest.tool.go_module:
        # Ağa çıkan araç: sürüm yalnızca ikiliden okunur; araç hiçbir durumda çalıştırılmaz
        # (orbis.execution.offline). Yapı bilgisi yoksa sürüm bilinmiyor.
        found = go_build_version(path, manifest.tool.go_module)
        if found.kind in ("not-go", "other"):
            seen = (
                _("Go ikilisi değil")
                if found.kind == "not-go"
                else _("başka bir Go modülü: {module}").format(module=found.module)
            )
            return HealthReport(
                manifest.id,
                exe,
                True,
                None,
                None,
                _("beklenen araç değil — farklı bir program olabilir"),
                hints,
                Health.FAIL,
                (
                    _("'{exe}' ({binary}): {seen}; beklenen {module}.").format(
                        exe=exe, binary=found.binary, seen=seen, module=manifest.tool.go_module
                    ),
                    _(
                        "Doğru aracı kurup gerekirse: orbis config set tools.{id}.executable <ad>"
                    ).format(id=manifest.id),
                ),
            )
        if found.kind == "devel" or found.core is None:
            return unknown(
                _(
                    "{name} ikilisinde sürüm yok ({full}; kaynaktan derlenmiş olabilir). Araç ağa "
                    "çıktığı için orbis onu sürüm için çalıştırmadı; sürüm doğrulanamadı."
                ).format(name=manifest.name, full=found.full or "?")
            )
        version = found.core
        notes0.append(_("Sürüm ikilinin Go yapı bilgisinden okundu; araç çalıştırılmadı."))
        if found.full != found.core:
            notes0.append(_("Go sürümü: {full}").format(full=found.full))
    else:
        argv = [path, *manifest.tool.version_command]
        if manifest.tool.version_probe_offline:
            if not await netns_available():
                return unknown(
                    _(
                        "{name} sürüm sorgusunda ağa çıkıyor; orbis onu ağsız çalıştıramadığı "
                        "(unshare -rn yok) için çalıştırmadı."
                    ).format(name=manifest.name)
                )
            argv = ["unshare", "-rn", *argv]
            notes0.append(_("Sürüm komutu boş bir ağ ad alanında çalıştırıldı (unshare -rn)."))
        try:
            _rc, out = await engine.probe(argv)
        except ToolNotFoundError:
            return not_found

    m = re.search(manifest.tool.version_regex, out) if version is None else None
    if version is None and not m:
        first = next((ln.strip() for ln in out.splitlines() if ln.strip()), _("(çıktı yok)"))
        return HealthReport(
            manifest.id,
            exe,
            True,
            None,
            None,
            _("beklenmeyen sürüm çıktısı — farklı bir program olabilir veya çalışmıyor"),
            hints,
            Health.FAIL,
            (
                _(
                    "'{exe}' bulundu ama {name} gibi davranmıyor (ör. Python 'httpx' CLI ≠ "
                    "ProjectDiscovery httpx)."
                ).format(exe=exe, name=manifest.name),
                _("Çıktı: {v0}").format(v0=first[:160]),
                _(
                    "Doğru aracı kurup gerekirse: orbis config set tools.{id}.executable <ad>"
                ).format(id=manifest.id),
            ),
        )

    if version is None:
        assert m is not None  # noqa: S101
        version = m.group(1)
    supported = version_satisfies(version, manifest.tool.supported_versions)
    status = Health.OK
    notes: list[str] = notes0
    message = _("hazır")
    if not supported:
        status = Health.WARN
        message = _("desteklenmeyen sürüm (beklenen {supported_versions})").format(
            supported_versions=manifest.tool.supported_versions
        )
    if not manifest.structured_output:
        status = Health.WARN
        notes.append(_("Yapılandırılmış çıktı yok; metin parser kullanılıyor (text-fallback)"))
    if manifest.requires_wordlist:
        cfg = config or Config()
        missing = [p for p in ("fast", "standard", "deep") if not _wordlist_ok(cfg, p)]
        if missing:
            status = Health.WARN
            notes.append(
                _(
                    "Wordlist bulunamadı ({v0}): orbis config set wordlists.web.<profil> <yol> "
                    "veya SecLists kurun"
                ).format(v0=", ".join(missing))
            )
    if manifest.requires_root_for and not is_root():
        path = shutil.which(exe, path=minimal_env().get("PATH")) or exe
        if not _has_raw_socket_capability(path):
            notes.append(
                _(
                    "Ham soket yetkisi yok: {v0} için --sudo veya setcap "
                    "cap_net_raw,cap_net_admin+eip gerekir (varsayılan profiller etkilenmez)"
                ).format(v0=", ".join(manifest.requires_root_for))
            )
    return HealthReport(
        manifest.id, exe, True, version, supported, message, hints, status, tuple(notes)
    )


def _wordlist_ok(cfg: Config, profile: str) -> bool:
    path = cfg.wordlist(profile)
    return path is not None and path.is_file() and os.access(path, os.R_OK)
