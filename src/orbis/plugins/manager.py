"""Plugin registry (spec 6.5; Faz 6).

- Yerleşik adaptörler platform paketindedir (``core``).
- Harici plugin'ler ``orbis.plugins`` entry point grubuyla keşfedilir. Entry point,
  ``(knowledge=..., executable=...)`` anahtar argümanlarını kabul eden ve bir adaptör döndüren
  bir çağrılabilir göstermelidir; adaptörün ``manifest`` özelliği doğrulanmış bir ``Manifest``,
  isteğe bağlı ``parsers`` listesi kaydedilir.
- Güven seviyesi kaynaktan belirlenir (``orbis.plugins.trust``). **Onaylanmamış** bir harici
  plugin'in kodu içe aktarılmaz; "onay bekliyor" olarak listelenir (``orbis plugin install``).
- Her plugin hatası yalıtılır ve kodla raporlanır: E2005 uyumsuz ``plugin_api``, E2006 kimlik
  çakışması / çekirdeği ezme, E2007 yükleme veya sözleşme hatası. Bir plugin, ``SystemExit``
  dahil, platformu düşüremez.
- Keşif ve yükleme hiçbir dış süreç başlatmaz ve ağa çıkmaz (T5, T12; testli).
"""

from __future__ import annotations

import importlib
import logging
import sys
import tomllib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from importlib.metadata import Distribution, EntryPoint, entry_points
from pathlib import Path
from typing import Any

from orbis.adapters.base import Adapter
from orbis.adapters.dnsx.adapter import DnsxAdapter
from orbis.adapters.ffuf.adapter import FfufAdapter
from orbis.adapters.gobuster.adapter import GobusterAdapter
from orbis.adapters.httpx.adapter import HttpxAdapter
from orbis.adapters.nmap.adapter import NmapAdapter
from orbis.adapters.whatweb.adapter import WhatWebAdapter
from orbis.core.config import Config
from orbis.core.exceptions import OrbisError, PluginApiError
from orbis.core.models.enums import Trust
from orbis.i18n import _
from orbis.knowledge.service import KnowledgeService
from orbis.parsers import base as parser_registry
from orbis.plugins.api import check_plugin_api
from orbis.plugins.manifest import Manifest
from orbis.plugins.trust import TrustStore, normalize_dist

log = logging.getLogger(__name__)

ENTRY_POINT_GROUP = "orbis.plugins"
BUILTIN: tuple[Callable[..., Any], ...] = (
    NmapAdapter,
    FfufAdapter,
    WhatWebAdapter,
    HttpxAdapter,
    GobusterAdapter,
    DnsxAdapter,
)


class PluginStatus(StrEnum):
    LOADED = "loaded"
    PENDING = "pending"  # onay bekliyor: kodu içe aktarılmadı
    REJECTED = "rejected"


@dataclass
class PluginInfo:
    id: str
    source: str  # "builtin" | "entry_point:<dağıtım>" | "local:<dizin>"
    trust: Trust
    status: PluginStatus = PluginStatus.LOADED
    dist: str | None = None
    dist_version: str | None = None
    adapter: Adapter | None = None
    manifest: Manifest | None = None
    error: str | None = None
    error_code: str | None = None
    fix: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status is PluginStatus.LOADED and self.adapter is not None

    @property
    def version(self) -> str | None:
        return self.manifest.version if self.manifest else self.dist_version

    @property
    def plugin_api(self) -> str | None:
        return self.manifest.plugin_api if self.manifest else None


@dataclass(frozen=True)
class LocalEntryPoint:
    """``plugin dev`` dizinindeki ``pyproject.toml`` girdisi (``ad = "modül:nesne"``)."""

    name: str
    value: str
    root: Path

    def load(self) -> Any:
        module_name, _sep, attr = self.value.partition(":")
        src = self.root / "src"
        path = str(src if src.is_dir() else self.root)
        sys.path.insert(0, path)
        try:
            obj: Any = importlib.import_module(module_name.strip())
        finally:
            if path in sys.path:
                sys.path.remove(path)
        for part in filter(None, attr.strip().split(".")):
            obj = getattr(obj, part)
        return obj


def local_entry_points(root: Path) -> list[LocalEntryPoint]:
    """Plugin dizinindeki ``[project.entry-points."orbis.plugins"]`` girdileri (kod çalıştırmaz)."""
    pyproject = root / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    eps = data.get("project", {}).get("entry-points", {}).get(ENTRY_POINT_GROUP, {})
    return [LocalEntryPoint(str(n), str(v), root) for n, v in eps.items()]


class PluginRegistry:
    def __init__(
        self,
        knowledge: KnowledgeService | None = None,
        config: Config | None = None,
        *,
        entry_point_loader: Callable[[], Iterable[EntryPoint]] | None = None,
        trust: TrustStore | None = None,
    ) -> None:
        self.knowledge = knowledge or KnowledgeService()
        self.config = config or Config()
        self.trust = trust or TrustStore(self.config)
        self._loader = entry_point_loader or (lambda: entry_points(group=ENTRY_POINT_GROUP))
        self.plugins: dict[str, PluginInfo] = {}
        self.pending: list[PluginInfo] = []
        self.rejected: list[PluginInfo] = []
        self._load()

    @property
    def adapters(self) -> dict[str, Adapter]:
        return {pid: p.adapter for pid, p in self.plugins.items() if p.adapter is not None}

    def all(self) -> Iterator[PluginInfo]:
        yield from self.plugins.values()
        yield from self.pending
        yield from self.rejected

    # ------------------------------------------------------------------ yükleme
    def _load(self) -> None:
        for factory in BUILTIN:
            adapter = factory(knowledge=self.knowledge, executable=self._exe_for(factory))
            self.plugins[adapter.id] = PluginInfo(
                id=adapter.id,
                source="builtin",
                trust=Trust.CORE,
                adapter=adapter,
                manifest=adapter.manifest,
            )
        for ep in self._safe_entry_points():
            self._discover(ep)
        for key, root in self.trust.dev_paths().items():
            self._load_local(key, root)

    def _safe_entry_points(self) -> list[EntryPoint]:
        try:
            return list(self._loader())
        except Exception as exc:  # bozuk bir dist-info keşfi tümden durdurmamalı
            log.warning("plugin keşfi başarısız: %s", exc)
            return []

    def _exe_for(self, factory: Callable[..., Any]) -> str | None:
        tool_id = getattr(factory, "id", None)
        if tool_id is None:
            return None
        return self.config.get(f"tools.{tool_id}.executable")

    def _discover(self, ep: EntryPoint) -> None:
        dist_obj = getattr(ep, "dist", None)
        dist = str(getattr(dist_obj, "name", None) or ep.name)
        version = getattr(dist_obj, "version", None)
        version = str(version) if version is not None else None
        check = self.trust.verify(
            dist, version, dist_obj if isinstance(dist_obj, Distribution) else None
        )
        trust = Trust.VERIFIED if check.ok else Trust.COMMUNITY
        source = f"entry_point:{normalize_dist(dist)}"
        mismatch = _(
            "Kurulu dosyalar verified kaydındaki özetle uyuşmuyor (değiştirilmiş kurulum ya da "
            "farklı derleme); community olarak ele alınıyor (ADR-012)."
        )
        if not self.trust.is_acknowledged(dist, version, check.ack_token):
            acked = self.trust.acknowledged_version(dist)
            if check.status == "mismatch":
                why = mismatch + " " + _("Onay yeniden gerekli.")
            elif acked:
                why = _("Paket sürümü değişti ({old} → {new}); onay yeniden gerekli.").format(
                    old=acked, new=version
                )
            else:
                why = _("Harici plugin; kodu onay verilmeden yüklenmez.")
            self.pending.append(
                PluginInfo(
                    id=ep.name,
                    source=source,
                    trust=trust,
                    status=PluginStatus.PENDING,
                    dist=dist,
                    dist_version=version,
                    error=why,
                    fix=f"orbis plugin install {normalize_dist(dist)}",
                )
            )
            return
        self._import(ep.load, ep.name, source, trust, dist, version)
        if check.status == "mismatch":
            for info in self.plugins.values():
                if info.source == source:
                    info.warnings.append(mismatch)

    def _load_local(self, key: str, root: Path) -> None:
        source = f"local:{root}"
        try:
            eps = local_entry_points(root)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            self._reject(key, source, Trust.LOCAL, "E2007", str(exc))
            return
        if not eps:
            self._reject(
                key,
                source,
                Trust.LOCAL,
                "E2007",
                _("pyproject.toml'da orbis.plugins entry point'i yok"),
            )
        for ep in eps:
            self._import(ep.load, ep.name, source, Trust.LOCAL, None, None)

    def _reject(
        self,
        name: str,
        source: str,
        trust: Trust,
        code: str,
        message: str,
        fix: str | None = None,
        *,
        dist: str | None = None,
        version: str | None = None,
        manifest: Manifest | None = None,
    ) -> None:
        self.rejected.append(
            PluginInfo(
                id=name,
                source=source,
                trust=trust,
                status=PluginStatus.REJECTED,
                dist=dist,
                dist_version=version,
                manifest=manifest,
                error=message,
                error_code=code,
                fix=fix,
            )
        )
        log.warning("plugin reddedildi: %s %s (%s)", name, code, message)

    def _import(
        self,
        load: Callable[[], Any],
        name: str,
        source: str,
        trust: Trust,
        dist: str | None,
        version: str | None,
    ) -> None:
        try:
            factory = load()
            adapter = factory(knowledge=self.knowledge, executable=None)
        except KeyboardInterrupt:
            raise
        except BaseException as exc:
            message = _("yüklenemedi: {kind}: {exc}").format(kind=type(exc).__name__, exc=exc)
            self._reject(name, source, trust, "E2007", message, dist=dist, version=version)
            return

        manifest = getattr(adapter, "manifest", None)
        if not isinstance(manifest, Manifest):
            message = _("adaptörün 'manifest' özelliği doğrulanmış bir Manifest değil")
            self._reject(name, source, trust, "E2007", message, dist=dist, version=version)
            return
        try:
            warnings = check_plugin_api(manifest.plugin_api, manifest.id)
        except PluginApiError as exc:
            self._reject(
                manifest.id,
                source,
                trust,
                exc.code,
                exc.what,
                exc.fix,
                manifest=manifest,
                dist=dist,
                version=version,
            )
            return
        if not isinstance(adapter, Adapter) or getattr(adapter, "id", None) != manifest.id:
            message = _("Adapter sözleşmesini (id, build, explain, coverage) karşılamıyor")
            self._reject(
                manifest.id,
                source,
                trust,
                "E2007",
                message,
                manifest=manifest,
                dist=dist,
                version=version,
            )
            return
        existing = self.plugins.get(manifest.id)
        if existing is not None:
            if existing.trust is Trust.CORE:
                message = _("'{id}' bir çekirdek (core) adaptörün kimliği; ezilemez.").format(
                    id=manifest.id
                )
                fix = _("Plugin'e farklı bir kimlik verin (ör. '{id}-ext').").format(id=manifest.id)
            else:
                message = _("'{id}' kimliği iki plugin tarafından tanımlanmış: {a} ve {b}").format(
                    id=manifest.id, a=existing.source, b=source
                )
                fix = _("Plugin'lerden birini kaldırın: orbis plugin revoke <dağıtım>")
            self._reject(
                manifest.id,
                source,
                trust,
                "E2006",
                message,
                fix,
                manifest=manifest,
                dist=dist,
                version=version,
            )
            return

        override = self.config.get(f"tools.{manifest.id}.executable")
        if override and hasattr(adapter, "executable"):
            adapter.executable = override

        info = PluginInfo(
            id=manifest.id,
            source=source,
            trust=trust,
            dist=dist,
            dist_version=version,
            adapter=adapter,
            manifest=manifest,
            warnings=list(warnings),
        )
        if manifest.trust is not trust and manifest.trust in (Trust.CORE, Trust.VERIFIED):
            info.warnings.append(
                _(
                    "Manifestteki 'trust: {declared}' beyanı yok sayıldı; güven seviyesi "
                    "kaynaktan belirlenir ({actual})."
                ).format(declared=manifest.trust.value, actual=trust.value)
            )
        if trust is Trust.COMMUNITY:
            info.warnings.append(
                _("İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur.")
            )
        elif trust is Trust.LOCAL:
            info.warnings.append(
                _("Yerel geliştirme plugin'i (orbis plugin dev): platformla aynı yetkide çalışır.")
            )
        for parser in getattr(adapter, "parsers", ()) or ():
            ref = f"{getattr(parser, 'id', '?')}@{getattr(parser, 'version', '?')}"
            try:
                parser_registry.get_parser(ref)
            except OrbisError:
                parser_registry.register(parser)
            except Exception as exc:
                info.warnings.append(f"Parser {ref}: {exc}")
            else:
                info.warnings.append(
                    _("Parser {ref} zaten kayıtlı; plugin sürümü yok sayıldı").format(ref=ref)
                )
        self.plugins[manifest.id] = info
