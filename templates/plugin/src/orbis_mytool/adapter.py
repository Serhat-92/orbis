"""mytool adaptörü. Davranışın çoğu ``manifest.yaml``'dan gelir; burada yalnızca araca özgü
olanlar var. Yalnızca ``orbis.sdk`` içe aktarın: iç modüller sözleşme değildir (SDK003)."""

from __future__ import annotations

from orbis.sdk import BaseAdapter, ScanRequest, Target

from .parser import MytoolJsonlParser


class MytoolAdapter(BaseAdapter):
    id = "mytool"  # manifest.id ile aynı olmalı (SDK004)
    parsers = (MytoolJsonlParser(),)  # manifestteki output.primary.parser buradan çözülür
    target_flag = None  # None: hedefler "--" ayracından sonra (SDK009)

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # Her çalıştırmada sabit kalan, araca özgü bayraklar. Kullanıcı değeri buraya
        # doğrudan girmez; girerse önce doğrulayın (InputError).
        return ["-silent"]
