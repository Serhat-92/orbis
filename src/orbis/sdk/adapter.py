"""SDK adaptör tabanı (spec 6.6).

``BaseAdapter`` manifest tabanlı bir adaptörün ortak işlerini yapar: hedef doğrulama (T1/T2),
profil ve risk, ham argümanların yasak bayraklara karşı denetimi, zaman aşımı, çıktı dosyası
bayrakları, parametre açıklamaları (plugin'in kendi KB dizininden) ve standart argv düzeni.

Bir plugin çoğu zaman yalnızca şunları yazar::

    class MyAdapter(BaseAdapter):
        id = "mytool"                 # manifest.yaml ile aynı

        def tool_args(self, request, targets):   # isteğe bağlı: araca özgü sabit bayraklar
            return ["--no-color"]

Standart argv: ``[çalıştırılabilir, *profil, *ham, *tool_args, *sabitleme, *çıktı, "--",
*hedefler]``. Hedefler ``--`` ayracından sonra gelir; ``target_flag`` verilirse her hedef o
bayrakla verilir (ör. ``-u URL``). ``build`` saf olmalıdır: dosya yazmaz, ağa çıkmaz, süreç
başlatmaz (``orbis plugin test`` denetler).
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from orbis.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from orbis.adapters.common import ManifestAdapter
from orbis.knowledge.service import KnowledgeService
from orbis.normalize import Target
from orbis.plugins.manifest import Manifest

if TYPE_CHECKING:
    from orbis.sdk.parser import BaseParser


class BaseAdapter(ManifestAdapter):
    id: ClassVar[str]
    # Varsayılan: adaptör modülünün yanındaki ``manifest.yaml``
    manifest_file: ClassVar[Path]
    # Plugin'in kendi parser'ları (manifestteki ``output.primary.parser`` buradan çözülür)
    parsers: ClassVar[Sequence[BaseParser]] = ()
    # None: hedefler ``--`` ayracından sonra; aksi hâlde her hedef bu bayrakla (ör. "-u")
    target_flag: ClassVar[str | None] = None

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        if "manifest_file" not in cls.__dict__:
            module = sys.modules.get(cls.__module__)
            file = getattr(module, "__file__", None)
            if file:
                cls.manifest_file = Path(file).with_name("manifest.yaml")

    def __init__(
        self,
        manifest: Manifest | None = None,
        knowledge: KnowledgeService | None = None,
        executable: str | None = None,
    ) -> None:
        super().__init__(manifest=manifest, knowledge=knowledge, executable=executable)
        if knowledge is not None and self.knowledge_dir is not None:
            knowledge.add_tool_source(self.id, self.knowledge_dir)

    # ------------------------------------------------------------------ KB
    @property
    def knowledge_dir(self) -> Path | None:
        """Manifestteki ``knowledge.params_dir``'in üst dizini (``tool.yaml`` + ``params/``)."""
        ref = self.manifest.knowledge
        if ref is None:
            return None
        return (self.manifest_file.parent / ref.params_dir).resolve().parent

    @cached_property
    def kb(self) -> KnowledgeService:
        kb = self._kb or KnowledgeService()
        if self.knowledge_dir is not None:
            kb.add_tool_source(self.id, self.knowledge_dir)
        return kb

    # ------------------------------------------------------------------ build
    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        """Araca özgü sabit bayraklar (profil ve ham argümanlardan sonra). Varsayılan: yok."""
        return []

    def target_args(self, targets: tuple[Target, ...]) -> list[str]:
        values = [t.value for t in targets]
        if self.target_flag is None:
            return ["--", *values]
        return [x for v in values for x in (self.target_flag, v)]

    def primary_output(self) -> Path:
        """``argv_template``'teki ``{workdir}/...`` yolundan çıktı dosyasının göreli adı."""
        for token in self.manifest.output["primary"].argv_template:
            if "{workdir}/" in token:
                return Path(token.split("{workdir}/", 1)[1])
        return Path("raw.out")

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        targets = self.targets(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        extra = self.tool_args(request, targets)
        all_args = [*args, *raw, *extra]
        argv = (
            self.executable,
            *all_args,
            *self.pin_args(request),
            *self.output_args(workdir),
            *self.target_args(targets),
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=tuple(t.value for t in targets),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", self.primary_output(), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=self.requires_root(all_args),
            ports=self.ports_of(targets),
            raw_args=raw,
        )

    # ------------------------------------------------------------------ coverage
    def coverage_domain(self, spec: CommandSpec) -> str:
        """Coverage alanı: neyin kontrol edildiği (ör. ``ports:1-1000``). Varsayılan: profil
        argümanları; daha kesin bir alan için geçersiz kılın."""
        # Çıktı bayrakları (``-json``, ``--log-json=…``) neyin kontrol edildiğini değiştirmez.
        template = self.manifest.output["primary"].argv_template
        fixed = {t for t in template if "{workdir}" not in t}
        prefixes = tuple(
            p for t in template if "{workdir}" in t if (p := t.split("{workdir}", 1)[0])
        )
        options = [
            a
            for a in spec.argv[1:]
            if a.startswith("-")
            and a != "--"
            and a not in fixed
            and not (prefixes and a.startswith(prefixes))
        ]
        return "args:" + " ".join(options) if options else "default"

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        checks = [rule.check for rule in self.manifest.coverage]
        domain = self.coverage_domain(spec)
        return [CoverageClaim(t, check, domain) for t in spec.targets for check in checks]
