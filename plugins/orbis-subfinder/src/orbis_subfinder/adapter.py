"""Subfinder adaptörü (yalnızca ``orbis.sdk``): pasif alt alan adı keşfi.

Hedefe paket gönderilmez (``contacts_target: false``); bulunan adlar envanterde kapsam
**adayı** olur ve kullanıcı kapsamı genişletmedikçe hiçbir taramanın girdisi olmaz.
"""

from __future__ import annotations

from pathlib import Path

from orbis.sdk import BaseAdapter, CommandSpec, InputError, ScanRequest, Target

from .parser import SubfinderJsonlParser

# Her zaman eklenen, kaldırılamayan bayrak: güncelleme denetimi kapalı (ağ dışına tek
# çıkış pasif kaynak sorgularıdır; bunlar önizlemede "-d" açıklamasında belirtilir).
ENFORCED_ARGS = ("-duc",)
PROTECTED_FLAGS = frozenset({"-duc", "-disable-update-check", "-up", "-update"})


class SubfinderAdapter(BaseAdapter):
    id = "subfinder"
    parsers = (SubfinderJsonlParser(),)
    target_flag = "-d"  # her kök alan adı -d ile

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # -cs: her adın hangi pasif kaynaktan geldiği
        return [*ENFORCED_ARGS, "-silent", "-nc", "-cs"]

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        profile = self.manifest.profiles.get(request.profile)
        for tok in [*(profile.args if profile else ()), *request.raw_args]:
            if tok.split("=", 1)[0] in PROTECTED_FLAGS:
                raise InputError(
                    f"{tok}: bu bayrak platform tarafından zorunlu eklenir, değiştirilemez"
                )
        spec = super().build(request, workdir)
        if not all(a in spec.argv for a in ENFORCED_ARGS):  # pragma: no cover - savunma
            raise InputError("zorunlu bayraklar eksik")
        return spec
