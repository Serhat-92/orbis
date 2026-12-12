"""Plugin registry (spec 6.5).

- Yerleşik adaptörler platform paketindedir (``trust: core``).
- Harici plugin'ler ``orbis.plugins`` entry point grubuyla keşfedilir. Entry point,
  ``(knowledge=..., executable=...)`` anahtar argümanlarını kabul eden ve bir adaptör
  döndüren bir çağrılabilir göstermelidir. Adaptörün ``manifest`` özelliği
  Pydantic şemasıyla doğrulanır; isteğe bağlı ``parsers`` listesi kaydedilir.
- Harici bir plugin kendini ``core`` ilan edemez; ``community``'ye düşürülür.
  Python plugin'leri platformla aynı süreçte, aynı yetkiyle çalışır (T5).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from typing import Any

from orbis.adapters.base import Adapter
from orbis.adapters.dnsx.adapter import DnsxAdapter
from orbis.adapters.ffuf.adapter import FfufAdapter
from orbis.adapters.gobuster.adapter import GobusterAdapter
from orbis.adapters.httpx.adapter import HttpxAdapter
from orbis.adapters.nmap.adapter import NmapAdapter
from orbis.adapters.whatweb.adapter import WhatWebAdapter
from orbis.core.config import Config
from orbis.core.exceptions import OrbisError
from orbis.core.models.enums import Trust
from orbis.i18n import _
from orbis.knowledge.service import KnowledgeService
from orbis.parsers import base as parser_registry
from orbis.plugins.manifest import Manifest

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


@dataclass
class PluginInfo:
    id: str
    source: str  # "builtin" | "entry_point:<dağıtım>"
    trust: Trust
    adapter: Adapter | None = None
    manifest: Manifest | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.adapter is not None and self.error is None


class PluginRegistry:
    def __init__(
        self,
        knowledge: KnowledgeService | None = None,
        config: Config | None = None,
        *,
        entry_point_loader: Callable[[], Iterable[EntryPoint]] | None = None,
    ) -> None:
        self.knowledge = knowledge or KnowledgeService()
        self.config = config or Config()
        self._loader = entry_point_loader or (lambda: entry_points(group=ENTRY_POINT_GROUP))
        self.plugins: dict[str, PluginInfo] = {}
        self.rejected: list[PluginInfo] = []
        self._load()

    @property
    def adapters(self) -> dict[str, Adapter]:
        return {pid: p.adapter for pid, p in self.plugins.items() if p.adapter is not None}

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
        for ep in self._loader():
            self._load_entry_point(ep)

    def _exe_for(self, factory: Callable[..., Any]) -> str | None:
        tool_id = getattr(factory, "id", None)
        if tool_id is None:
            return None
        return self.config.get(f"tools.{tool_id}.executable")

    def _load_entry_point(self, ep: EntryPoint) -> None:
        dist = getattr(getattr(ep, "dist", None), "name", None) or ep.value
        source = f"entry_point:{dist}"
        try:
            factory = ep.load()
            adapter = factory(knowledge=self.knowledge, executable=None)
            manifest = getattr(adapter, "manifest", None)
            if not isinstance(manifest, Manifest):
                raise TypeError(_("adaptörün 'manifest' özelliği doğrulanmış bir Manifest değil"))
            if not isinstance(adapter, Adapter) or getattr(adapter, "id", None) != manifest.id:
                raise TypeError(
                    _("Adapter sözleşmesini (id, build, explain, coverage) karşılamıyor")
                )
            if manifest.id in self.plugins:
                raise ValueError(_("'{id}' kimliği zaten kayıtlı").format(id=manifest.id))
        except (OrbisError, Exception) as exc:
            info = PluginInfo(id=ep.name, source=source, trust=Trust.COMMUNITY, error=str(exc))
            self.rejected.append(info)
            log.warning("plugin reddedildi: %s (%s)", ep.name, exc)
            return

        info = PluginInfo(
            id=manifest.id, source=source, trust=manifest.trust, adapter=adapter, manifest=manifest
        )
        if manifest.trust is Trust.CORE:
            info.trust = Trust.COMMUNITY
            info.warnings.append("Harici plugin 'core' güven seviyesi ilan edemez → community")
        if info.trust is Trust.COMMUNITY:
            info.warnings.append(
                "İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur."
            )
        for parser in getattr(adapter, "parsers", ()) or ():
            ref = f"{parser.id}@{parser.version}"
            try:
                parser_registry.get_parser(ref)
            except OrbisError:
                parser_registry.register(parser)
            else:
                info.warnings.append(f"Parser {ref} zaten kayıtlı; plugin sürümü yok sayıldı")
        self.plugins[manifest.id] = info
