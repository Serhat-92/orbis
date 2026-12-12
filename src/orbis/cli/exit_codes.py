"""CLI çıkış kodları (spec 6.3). Betikler bu tabloya güvenebilir; değişiklik kırıcıdır.

| Kod | Anlam |
|---|---|
| 0 | Başarı |
| 1 | Genel hata (araç başarısız, zaman aşımı, geçersiz workflow dosyası …) |
| 2 | Kullanım hatası (geçersiz argüman veya girdi, E1xxx) |
| 3 | Kapsam reddi (E3002; hiçbir süreç başlamadı) |
| 4 | Kullanıcı iptali (Ctrl+C, onayın reddedilmesi, iptal edilen workflow) |
| 5 | Araç bulunamadı (E2001) |
| 6 | Onay bekliyor: workflow etkileşimsiz modda duraklatıldı (orbis'e özgü; spec 6.3 dışı) |
"""

from __future__ import annotations

from enum import IntEnum

from orbis.core.exceptions import (
    InputError,
    OrbisError,
    ScopeRuleError,
    ScopeViolationError,
    ToolNotFoundError,
)


class ExitCode(IntEnum):
    OK = 0
    ERROR = 1
    USAGE = 2
    SCOPE_DENIED = 3
    CANCELLED = 4
    TOOL_NOT_FOUND = 5
    PENDING_APPROVAL = 6


def for_error(exc: OrbisError) -> ExitCode:
    if isinstance(exc, ScopeViolationError):
        return ExitCode.SCOPE_DENIED
    if isinstance(exc, ToolNotFoundError):
        return ExitCode.TOOL_NOT_FOUND
    if isinstance(exc, InputError | ScopeRuleError):
        return ExitCode.USAGE
    return ExitCode.ERROR
