"""Platform genelinde kullanılan sabit değer kümeleri."""

from __future__ import annotations

from enum import StrEnum

from orbis.i18n import N_, translate


class Risk(StrEnum):
    """İşlem risk düzeyi (spec 5.1)."""

    PASSIVE = "passive"
    ACTIVE_LIGHT = "active-light"
    ACTIVE = "active"
    INTRUSIVE = "intrusive"

    @property
    def label_tr(self) -> str:
        return {
            Risk.PASSIVE: N_("PASİF"),
            Risk.ACTIVE_LIGHT: N_("AKTİF-HAFİF"),
            Risk.ACTIVE: N_("AKTİF"),
            Risk.INTRUSIVE: N_("MÜDAHALECİ"),
        }[self]

    @property
    def label(self) -> str:
        """Arayüz dilinde etiket (``label_tr`` kaynak metin ve msgid'dir)."""
        return translate(self.label_tr)

    @property
    def rank(self) -> int:
        return list(Risk).index(self)

    @classmethod
    def max(cls, *risks: Risk) -> Risk:
        return max(risks, key=lambda r: r.rank)


class TestType(StrEnum):
    """Kapsam kurallarının izin verdiği test türleri (spec 10.2)."""

    __test__ = False  # pytest bu sınıfı test sınıfı sanmasın

    PASSIVE = "passive"
    ACTIVE_DISCOVERY = "active-discovery"
    ACTIVE_WEB = "active-web"
    INTRUSIVE = "intrusive"


class Trust(StrEnum):
    CORE = "core"
    VERIFIED = "verified"
    COMMUNITY = "community"
    LOCAL = "local"


class ScanState(StrEnum):
    """Execution Engine durum makinesi (spec 6.7)."""

    PENDING = "PENDING"
    VALIDATING = "VALIDATING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    READY = "READY"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    DECLINED = "DECLINED"

    @property
    def is_terminal(self) -> bool:
        return self in _TERMINAL


_TERMINAL = frozenset(
    {
        ScanState.COMPLETED,
        ScanState.FAILED,
        ScanState.TIMEOUT,
        ScanState.CANCELLED,
        ScanState.REJECTED,
        ScanState.DECLINED,
    }
)


class ParseStatus(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    OK = "OK"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
