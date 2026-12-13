"""Subfinder adaptörü (yalnızca ``orbis.sdk``): pasif alt alan adı keşfi.

Hedefe paket gönderilmez (``contacts_target: false``); bulunan adlar envanterde kapsam
**adayı** olur ve kullanıcı kapsamı genişletmedikçe hiçbir taramanın girdisi olmaz.
"""

from __future__ import annotations

from orbis.sdk import BaseAdapter, ScanRequest, Target

from .parser import SubfinderJsonlParser


class SubfinderAdapter(BaseAdapter):
    id = "subfinder"
    parsers = (SubfinderJsonlParser(),)
    target_flag = "-d"  # her kök alan adı -d ile

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # -duc: güncelleme denetimi yok; -cs: her adın hangi pasif kaynaktan geldiği
        return ["-silent", "-nc", "-duc", "-cs"]
