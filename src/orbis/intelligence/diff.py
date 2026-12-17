"""Kapsam farkında tarama karşılaştırması — Scan Diff Engine (spec bölüm 9).

Naif diff "eskide vardı, yenide yok → kaldırıldı" der; yeni tarama daha dar bir port
aralığıyla yapıldıysa, yarıda kesildiyse ya da farklı bir wordlist kullandıysa bu yanlıştır.
Bu motor bir varlığı yalnızca yeni çalışma o varlığı ``complete`` olarak kapsadıysa
``REMOVED`` sayar; aksi hâlde ``UNVERIFIED`` der.

Modül saftır (veritabanı ve dosya sistemi bilmez): iki ``Snapshot`` alır, bir ``DiffResult``
döndürür. Anlık görüntüler ``core/services/diff.py`` içinde taramalardan kurulur.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.observation import (
    OBS_ENDPOINT,
    OBS_HOST,
    OBS_SERVICE,
    OBS_TECHNOLOGY,
)
from orbis.intelligence.coverage import COMPLETE, DOMAIN_EXACT_CHECKS
from orbis.normalize.port import parse_port_spec

OPEN_STATES = frozenset({"open", "open|filtered"})
DEFAULT_LENGTH_TOLERANCE = 0.10

# Teknoloji gözlemini üreten parser → onu kapsayan coverage check'i
TECH_CHECK_BY_PARSER = {
    "whatweb_json@1": "web_tech",
    "httpx_jsonl@1": "http_probe",
    "httpx_jsonl@2": "http_probe",
}
EXACT_URL_CHECKS = frozenset({"web_tech", "http_probe"})


class DiffStatus(StrEnum):
    NEW = "NEW"
    NEW_FIRST_COVERAGE = "NEW_FIRST_COVERAGE"
    CHANGED = "CHANGED"
    REMOVED = "REMOVED"
    UNVERIFIED = "UNVERIFIED"
    UNCHANGED = "UNCHANGED"

    @property
    def label_tr(self) -> str:
        return {
            DiffStatus.NEW: "Yeni",
            DiffStatus.NEW_FIRST_COVERAGE: "Yeni*",
            DiffStatus.CHANGED: "Değişti",
            DiffStatus.REMOVED: "Kaldırıldı",
            DiffStatus.UNVERIFIED: "Doğrulanamadı",
            DiffStatus.UNCHANGED: "Değişmedi",
        }[self]


class EntityKind(StrEnum):
    HOST = "host"
    SERVICE = "service"
    ENDPOINT = "endpoint"
    TECHNOLOGY = "technology"


@dataclass(frozen=True)
class ObservationRecord:
    type: str
    subject_key: str
    attributes: dict[str, Any]
    parser_id: str = ""


@dataclass(frozen=True)
class CoverageRecord:
    target_key: str
    check: str
    domain: str
    result: str


@dataclass
class Snapshot:
    """Bir veya daha fazla taramanın birleşik görünümü. Gözlemler zaman sırasıyla verilir;
    aynı anahtar için son gözlem geçerlidir."""

    label: str
    observations: Sequence[ObservationRecord]
    coverage: Sequence[CoverageRecord]
    scan_ids: tuple[str, ...] = ()
    _states: dict[tuple[EntityKind, str], ObservationRecord] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        kinds = {
            OBS_HOST: EntityKind.HOST,
            OBS_SERVICE: EntityKind.SERVICE,
            OBS_ENDPOINT: EntityKind.ENDPOINT,
            OBS_TECHNOLOGY: EntityKind.TECHNOLOGY,
        }
        for o in self.observations:
            kind = kinds.get(o.type)
            if kind is not None:
                self._states[(kind, o.subject_key)] = o

    def state(self, kind: EntityKind, key: str) -> ObservationRecord | None:
        return self._states.get((kind, key))

    def observed(self, kind: EntityKind, key: str) -> bool:
        """Varlık bu çalışmada "var" görüldü mü? Kapalı port / down host görülmüş sayılmaz."""
        o = self.state(kind, key)
        if o is None:
            return False
        if kind is EntityKind.SERVICE:
            return o.attributes.get("state") in OPEN_STATES
        if kind is EntityKind.HOST:
            return o.attributes.get("state") in (None, "up")
        return True

    def keys(self) -> set[tuple[EntityKind, str]]:
        return set(self._states)

    def complete(self, check: str) -> list[CoverageRecord]:
        return [c for c in self.coverage if c.check == check and c.result == COMPLETE]

    def checks(self) -> set[str]:
        return {c.check for c in self.coverage if c.result == COMPLETE}


@dataclass(frozen=True)
class DiffEntry:
    status: DiffStatus
    kind: EntityKind
    key: str
    detail: str
    old: dict[str, Any] | None = None
    new: dict[str, Any] | None = None


@dataclass
class DiffResult:
    old_label: str
    new_label: str
    entries: list[DiffEntry]
    coverage_summary: list[tuple[str, str]]  # (check, "her ikisi" | "yalnızca eski" | ...)

    def counts(self) -> dict[DiffStatus, int]:
        out = dict.fromkeys(DiffStatus, 0)
        for e in self.entries:
            out[e.status] += 1
        return out


# ---------------------------------------------------------------------------- covers()


def _ports(domain: str) -> tuple[tuple[int, int], ...] | None:
    if not domain.startswith("ports:"):
        return None  # "top:1000" gibi çözümlenemeyen alan: kapsama iddiası sayılmaz
    try:
        return parse_port_spec(domain.removeprefix("ports:"))
    except InvalidTargetError:
        return None


def _in_ranges(port: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(lo <= port <= hi for lo, hi in ranges)


def _split_service_key(key: str) -> tuple[str, str, int] | None:
    host, _, rest = key.rpartition(":")
    proto, _, port = rest.partition("/")
    if not host or not port.isdigit():
        return None
    return host, proto, int(port)


def _target_contains(target: str, ip: str) -> bool:
    if target == ip:
        return True
    if "/" in target:
        try:
            return ipaddress.ip_address(ip) in ipaddress.ip_network(target, strict=False)
        except ValueError:
            return False
    return False


def _service_covered(snap: Snapshot, key: str) -> bool:
    parts = _split_service_key(key)
    if parts is None:
        return False
    host, proto, port = parts
    for c in snap.complete(f"{proto}_ports"):
        ranges = _ports(c.domain)
        if c.target_key == host and ranges is not None and _in_ranges(port, ranges):
            return True
    return False


def _base_of(url: str, base: str) -> bool:
    prefix = base if base.endswith("/") else base + "/"
    return url == base or url.startswith(prefix)


def _endpoint_covered(snap: Snapshot, ref: Snapshot, url: str) -> bool:
    """Endpoint kapsandı mı? Ya aynı URL doğrudan yoklandı (web_tech/http_probe) ya da
    aynı temel URL için, ``ref`` ile birebir aynı wordlist/uzantı/derinlikle yol keşfi yapıldı."""
    for check in EXACT_URL_CHECKS:
        if any(c.target_key == url for c in snap.complete(check)):
            return True
    for check in DOMAIN_EXACT_CHECKS:
        ref_domains = {(c.target_key, c.domain) for c in ref.complete(check)}
        for c in snap.complete(check):
            if _base_of(url, c.target_key) and (c.target_key, c.domain) in ref_domains:
                return True
    return False


def _technology_covered(snap: Snapshot, key: str, observed_by: str) -> bool:
    url, _, _name = key.rpartition("#")
    check = TECH_CHECK_BY_PARSER.get(observed_by)
    if check is None:
        return False
    return any(c.target_key == url for c in snap.complete(check))


def _host_covered(snap: Snapshot, ip: str) -> bool:
    return any(_target_contains(c.target_key, ip) for c in snap.complete("host_discovery"))


def covers(snap: Snapshot, ref: Snapshot, kind: EntityKind, key: str) -> bool:
    """``snap`` çalışması bu varlığı ``complete`` olarak kapsadı mı? (``ref``: diğer çalışma)"""
    if kind is EntityKind.SERVICE:
        return _service_covered(snap, key)
    if kind is EntityKind.ENDPOINT:
        return _endpoint_covered(snap, ref, key)
    if kind is EntityKind.TECHNOLOGY:
        seen = ref.state(kind, key) or snap.state(kind, key)
        return _technology_covered(snap, key, seen.parser_id if seen else "")
    return _host_covered(snap, key)


# --------------------------------------------------------------- önemli nitelikler


def _length_changed(old: Any, new: Any, tolerance: float) -> bool:
    if not isinstance(old, int) or not isinstance(new, int):
        return False
    if old == new:
        return False
    base = max(abs(old), 1)
    return abs(new - old) / base > tolerance


def significant_changes(
    kind: EntityKind, old: dict[str, Any], new: dict[str, Any], tolerance: float
) -> list[tuple[str, Any, Any]]:
    """Spec 9.5: gürültü (``extra``, küçük boyut dalgalanması) değişiklik sayılmaz."""
    fields: tuple[str, ...]
    if kind is EntityKind.SERVICE:
        fields = ("state", "name", "product", "version")
    elif kind is EntityKind.ENDPOINT:
        fields = ("status_code", "redirect_to", "title")
    elif kind is EntityKind.TECHNOLOGY:
        fields = ("version",)
    else:
        fields = ()
    out = [(f, old.get(f), new.get(f)) for f in fields if old.get(f) != new.get(f)]
    if kind is EntityKind.ENDPOINT and _length_changed(
        old.get("content_length"), new.get("content_length"), tolerance
    ):
        out.append(("content_length", old.get("content_length"), new.get("content_length")))
    return out


# ------------------------------------------------------------------------- ayrıntılar


def _describe(kind: EntityKind, attrs: dict[str, Any]) -> str:
    if kind is EntityKind.SERVICE:
        prod = " ".join(str(x) for x in (attrs.get("product"), attrs.get("version")) if x)
        name = attrs.get("name") or "?"
        return f"{name} — {prod}" if prod else str(name)
    if kind is EntityKind.ENDPOINT:
        return str(attrs.get("status_code") or "?")
    if kind is EntityKind.TECHNOLOGY:
        return str(attrs.get("version") or "sürüm yok")
    return str(attrs.get("state") or "up")


def _change_text(
    kind: EntityKind,
    changes: list[tuple[str, Any, Any]],
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
) -> str:
    if (
        kind is EntityKind.SERVICE
        and old
        and new
        and {c[0] for c in changes} <= {"product", "version"}
    ):
        o_prod, n_prod = old.get("product") or "", new.get("product") or ""
        o_ver, n_ver = old.get("version") or "?", new.get("version") or "?"
        if o_prod == n_prod:  # spec 9.6: "Apache httpd 2.4.41 → 2.4.52"
            return f"{o_prod} {o_ver} → {n_ver}".strip()
        return f"{o_prod} {o_ver} → {n_prod} {n_ver}".strip()
    return "; ".join(f"{name}: {o!s} → {n!s}" for name, o, n in changes)


UNVERIFIED_REASON = {
    EntityKind.SERVICE: "(yeni çalışma bu portu tamamlanmış olarak kapsamadı)",
    EntityKind.ENDPOINT: "(yeni çalışma bu yolu aynı wordlist/uzantılarla kapsamadı)",
    EntityKind.TECHNOLOGY: "(yeni çalışmada aynı teknoloji tespiti yapılmadı)",
    EntityKind.HOST: "(yeni çalışmada host keşfi tamamlanmadı)",
}
REMOVED_REASON = {
    EntityKind.SERVICE: "(port tarandı, açık bulunmadı)",
    EntityKind.ENDPOINT: "(aynı wordlist ile kontrol edildi, bulunamadı)",
    EntityKind.TECHNOLOGY: "(aynı araçla tespit yapıldı, görülmedi)",
    EntityKind.HOST: "(host keşfi tamamlandı, yanıt yok)",
}


# ----------------------------------------------------------------------------- diff()

_ORDER = {
    DiffStatus.NEW: 0,
    DiffStatus.NEW_FIRST_COVERAGE: 1,
    DiffStatus.CHANGED: 2,
    DiffStatus.REMOVED: 3,
    DiffStatus.UNVERIFIED: 4,
    DiffStatus.UNCHANGED: 5,
}


def classify(
    old: Snapshot,
    new: Snapshot,
    kind: EntityKind,
    key: str,
    tolerance: float = DEFAULT_LENGTH_TOLERANCE,
) -> DiffEntry | None:
    in_old = old.observed(kind, key)
    in_new = new.observed(kind, key)
    o_state = old.state(kind, key)
    n_state = new.state(kind, key)
    o_attrs = dict(o_state.attributes) if o_state else None
    n_attrs = dict(n_state.attributes) if n_state else None

    if in_new and not in_old:
        assert n_attrs is not None  # noqa: S101
        if o_attrs is not None and kind is EntityKind.SERVICE:
            # Eskide açıkça kapalı/filtreli görülmüştü: durum değişikliği
            changes = significant_changes(kind, o_attrs, n_attrs, tolerance)
            return DiffEntry(
                DiffStatus.CHANGED,
                kind,
                key,
                _change_text(kind, changes, o_attrs, n_attrs),
                o_attrs,
                n_attrs,
            )
        status = DiffStatus.NEW if covers(old, new, kind, key) else DiffStatus.NEW_FIRST_COVERAGE
        return DiffEntry(status, kind, key, _describe(kind, n_attrs), None, n_attrs)

    if in_old and not in_new:
        assert o_attrs is not None  # noqa: S101
        if n_attrs is not None and kind is EntityKind.SERVICE:
            # Yeni çalışma portu açıkça kapalı/filtreli gördü
            changes = significant_changes(kind, o_attrs, n_attrs, tolerance)
            return DiffEntry(
                DiffStatus.CHANGED,
                kind,
                key,
                _change_text(kind, changes, o_attrs, n_attrs),
                o_attrs,
                n_attrs,
            )
        if covers(new, old, kind, key):
            return DiffEntry(DiffStatus.REMOVED, kind, key, REMOVED_REASON[kind], o_attrs, None)
        return DiffEntry(DiffStatus.UNVERIFIED, kind, key, UNVERIFIED_REASON[kind], o_attrs, None)

    if in_old and in_new:
        assert o_attrs is not None and n_attrs is not None  # noqa: S101
        changes = significant_changes(kind, o_attrs, n_attrs, tolerance)
        if changes:
            return DiffEntry(
                DiffStatus.CHANGED,
                kind,
                key,
                _change_text(kind, changes, o_attrs, n_attrs),
                o_attrs,
                n_attrs,
            )
        return DiffEntry(
            DiffStatus.UNCHANGED, kind, key, _describe(kind, n_attrs), o_attrs, n_attrs
        )
    return None  # iki çalışmada da "var" değil (ör. yalnızca kapalı port gözlemi)


def diff(
    old: Snapshot,
    new: Snapshot,
    *,
    tolerance: float = DEFAULT_LENGTH_TOLERANCE,
    kinds: Iterable[EntityKind] | None = None,
) -> DiffResult:
    wanted = set(kinds) if kinds is not None else set(EntityKind)
    entries = [
        e
        for kind, key in sorted(old.keys() | new.keys())
        if kind in wanted
        for e in [classify(old, new, kind, key, tolerance)]
        if e is not None
    ]
    entries.sort(key=lambda e: (_ORDER[e.status], e.kind.value, e.key))
    summary: list[tuple[str, str]] = []
    o_checks, n_checks = old.checks(), new.checks()
    for check in sorted(o_checks | n_checks):
        where = (
            "her ikisi"
            if check in o_checks and check in n_checks
            else ("yalnızca eski" if check in o_checks else "yalnızca yeni")
        )
        summary.append((check, where))
    return DiffResult(old.label, new.label, entries, summary)


SUMMARY_WORDS = {
    DiffStatus.NEW: "yeni",
    DiffStatus.NEW_FIRST_COVERAGE: "ilk kez kapsanan",
    DiffStatus.CHANGED: "değişen",
    DiffStatus.REMOVED: "kaldırılan",
    DiffStatus.UNVERIFIED: "doğrulanamayan",
    DiffStatus.UNCHANGED: "değişmeyen",
}


def entity_label(kind: EntityKind, key: str) -> str:
    """Kullanıcıya gösterilen varlık adı (CLI ve rapor ortak)."""
    if kind is EntityKind.SERVICE:
        host, _, rest = key.rpartition(":")
        return f"{host}  {rest}"
    if kind is EntityKind.TECHNOLOGY:
        url, _, name = key.rpartition("#")
        return f"{url}  [{name}]"
    return key


def summary_text(result: DiffResult, include_unchanged: bool = True) -> str:
    counts = result.counts()
    parts = [
        f"{counts[s]} {SUMMARY_WORDS[s]}"
        for s in DiffStatus
        if counts[s] and (include_unchanged or s is not DiffStatus.UNCHANGED)
    ]
    return ", ".join(parts) if parts else "fark yok"
