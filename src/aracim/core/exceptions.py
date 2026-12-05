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


class AracimError(Exception):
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
class InputError(AracimError):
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
class ToolError(AracimError):
    code = "E2000"


class ToolNotFoundError(ToolError):
    code = "E2001"


class UnsupportedToolVersionError(ToolError):
    code = "E2002"


class ManifestError(ToolError):
    code = "E2003"


class AdapterNotFoundError(ToolError):
    code = "E2004"


# E3xxx — kapsam
class ScopeError(AracimError):
    code = "E3000"


class ScopeViolationError(ScopeError):
    code = "E3002"


class ScopeRuleError(ScopeError):
    code = "E3003"


# E4xxx — yürütme
class ExecutionError(AracimError):
    code = "E4000"


class IllegalStateTransitionError(ExecutionError):
    code = "E4005"


class PrivilegeError(ExecutionError):
    code = "E4003"


# E5xxx — ayrıştırma
class ParseError(AracimError):
    code = "E5000"


class ParserNotFoundError(ParseError):
    code = "E5002"


# E6xxx — depolama
class StorageError(AracimError):
    code = "E6000"


class SchemaVersionError(StorageError):
    code = "E6002"
