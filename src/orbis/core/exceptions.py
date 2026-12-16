"""Hata kodlu istisna hiyerarşisi (bkz. spec 12.5).

Her hata dört parça taşır: kod, ne oldu, muhtemel neden, nasıl düzeltilir.

| Aralık | Alan |
|---|---|
| E1xxx | Girdi ve yapılandırma |
| E2xxx | Araç ve plugin |
| E3xxx | Kapsam |
| E4xxx | Yürütme |
| E5xxx | Ayrıştırma |
| E6xxx | Depolama |
| E7xxx | Workflow |
"""

from __future__ import annotations


class OrbisError(Exception):
    """Tüm platform hatalarının kökü."""

    code: str = "E0000"

    def __init__(
        self,
        what: str,
        *,
        why: str | None = None,
        fix: str | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(what)
        if code is not None:
            self.code = code
        self.what = what
        self.why = why
        self.fix = fix

    def __str__(self) -> str:
        return f"{self.code} {self.what}"


# E1xxx — girdi / yapılandırma
class InputError(OrbisError):
    code = "E1000"


class InvalidTargetError(InputError):
    code = "E1001"


class InvalidWorkspaceNameError(InputError):
    code = "E1003"


class WorkspaceNotFoundError(InputError):
    code = "E1004"


class WorkspaceExistsError(InputError):
    code = "E1005"


class NoActiveWorkspaceError(InputError):
    code = "E1006"


class InvalidProfileError(InputError):
    code = "E1007"


class PathTraversalError(InputError):
    code = "E1008"


class ConfigError(InputError):
    code = "E1009"


# E2xxx — araç / plugin
class ToolError(OrbisError):
    code = "E2000"


class ToolNotFoundError(ToolError):
    code = "E2001"


class UnsupportedToolVersionError(ToolError):
    code = "E2002"


class ManifestError(ToolError):
    code = "E2003"


class AdapterNotFoundError(ToolError):
    code = "E2004"


class PluginApiError(ToolError):
    """Eksik, geçersiz veya desteklenmeyen ``plugin_api`` (spec 18.5)."""

    code = "E2005"


class PluginConflictError(ToolError):
    """Aynı kimlik iki kaynaktan; çekirdek kimliği ezme denemesi."""

    code = "E2006"


class PluginLoadError(ToolError):
    """Plugin içe aktarılamadı, çalışırken hata verdi veya sözleşmeyi karşılamıyor."""

    code = "E2007"


class PluginNotInstalledError(ToolError):
    """``plugin install`` yalnızca pip/uv ile zaten kurulu paketleri keşfeder."""

    code = "E2008"


# E3xxx — kapsam
class ScopeError(OrbisError):
    code = "E3000"


class ScopeViolationError(ScopeError):
    code = "E3002"


class ScopeRuleError(ScopeError):
    code = "E3003"


# E4xxx — yürütme
class ExecutionError(OrbisError):
    code = "E4000"


class IllegalStateTransitionError(ExecutionError):
    code = "E4005"


class PrivilegeError(ExecutionError):
    code = "E4003"


# E5xxx — ayrıştırma
class ParseError(OrbisError):
    code = "E5000"


class ParserNotFoundError(ParseError):
    code = "E5002"


# E6xxx — depolama
class StorageError(OrbisError):
    code = "E6000"


class SchemaVersionError(StorageError):
    code = "E6002"


class EvidenceIntegrityError(StorageError):
    """Saklanan ham çıktı (kanıt) kayıttaki SHA-256 ile uyuşmuyor ya da yok (replay reddedilir)."""

    code = "E6003"
