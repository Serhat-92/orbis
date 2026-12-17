"""Bulgu sorguları ve durum yaşam döngüsü (spec 7.6).

Durum değişiklikleri yalnızca kullanıcı eylemidir: kim, ne zaman, hangi notla kaydedilir
(``finding_status_changes``) ve denetim günlüğüne yazılır. Taramalar durumu değiştirmez.
"""

from __future__ import annotations

import getpass
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from orbis.core.exceptions import InputError
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.intelligence.correlation import tool_of
from orbis.intelligence.findings import (
    ACCEPTED_RISK,
    FALSE_POSITIVE,
    RESOLVED,
    SEVERITIES,
    STATUSES,
    TRANSITIONS,
    can_transition,
)
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.findings import FindingRepository
from orbis.storage.tables import Evidence, Finding, FindingStatusChange, Scan

NOTE_REQUIRED = frozenset({FALSE_POSITIVE, ACCEPTED_RISK})
_ID_RE = re.compile(r"^(?:f-?)?(\d{1,6})$", re.IGNORECASE)


@dataclass(frozen=True)
class FindingSource:
    tool: str
    scan_short_id: str
    parser_id: str
    locator: str
    evidence_path: str | None
    argv: Sequence[str]
    observed_at: datetime | None


@dataclass(frozen=True)
class FindingView:
    finding: Finding
    sources: Sequence[FindingSource]
    changes: Sequence[FindingStatusChange]

    @property
    def tools(self) -> list[str]:
        return sorted({s.tool for s in self.sources})

    @property
    def seen_after_resolution(self) -> bool:
        """``resolved`` işaretlendikten sonra bir tarama bulguyu yeniden üretti mi?"""
        if self.finding.status != RESOLVED or not self.changes:
            return False
        resolved_at = _aware(self.changes[-1].created_at)
        return _aware(self.finding.last_seen) > resolved_at


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def normalize_finding_id(value: str) -> str:
    m = _ID_RE.match(value.strip())
    if m is None:
        raise InputError(
            _("Bulgu kimliği tanınmadı: {value}").format(value=value),
            fix=_("Örnek: F-0001"),
            code="E1015",
        )
    return f"F-{int(m.group(1)):04d}"


class FindingService:
    def __init__(self, db: Database, audit: AuditLog) -> None:
        self.db = db
        self.audit = audit

    def query(
        self,
        status: str | None = None,
        severity: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Sequence[Finding]:
        if status is not None and status not in STATUSES:
            raise InputError(
                _("Durum şunlardan biri olmalı: {v0}").format(v0=", ".join(STATUSES)), code="E1015"
            )
        if severity is not None and severity not in SEVERITIES:
            raise InputError(
                _("Önem derecesi şunlardan biri olmalı: {v0}").format(v0=", ".join(SEVERITIES)),
                code="E1015",
            )
        with self.db.session() as s:
            q = select(Finding).order_by(Finding.short_id)
            if status:
                q = q.where(Finding.status == status)
            if severity:
                q = q.where(Finding.severity == severity)
            return s.scalars(q.limit(limit).offset(offset)).all()

    def for_endpoints(self, endpoint_ids: Sequence[str]) -> dict[str, list[Finding]]:
        out: dict[str, list[Finding]] = {}
        if not endpoint_ids:
            return out
        with self.db.session() as s:
            for f in s.scalars(
                select(Finding)
                .where(Finding.endpoint_id.in_(endpoint_ids))
                .order_by(Finding.short_id)
            ):
                out.setdefault(f.endpoint_id or "", []).append(f)
        return out

    def for_services(self, service_ids: Sequence[str]) -> dict[str, list[Finding]]:
        """Endpoint'e bağlı olmayan, servis düzeyindeki bulgular (ör. sürüm açıklama)."""
        out: dict[str, list[Finding]] = {}
        if not service_ids:
            return out
        with self.db.session() as s:
            for f in s.scalars(
                select(Finding)
                .where(Finding.service_id.in_(service_ids), Finding.endpoint_id.is_(None))
                .order_by(Finding.short_id)
            ):
                out.setdefault(f.service_id or "", []).append(f)
        return out

    def show(self, finding_id: str) -> FindingView:
        sid = normalize_finding_id(finding_id)
        with self.db.session() as s:
            f = s.scalar(
                select(Finding)
                .options(selectinload(Finding.changes))
                .where(Finding.short_id == sid)
            )
            if f is None:
                raise InputError(_("Bulgu bulunamadı: {sid}").format(sid=sid), code="E1010")
            return FindingView(f, self._sources(s, f), list(f.changes))

    def _sources(self, s: Session, f: Finding) -> list[FindingSource]:
        out: list[FindingSource] = []
        for r in FindingRepository(s, rules=[]).sources(f.id):
            scan = s.get(Scan, r.scan_id)
            ev = s.get(Evidence, r.evidence_id) if r.evidence_id else None
            out.append(
                FindingSource(
                    tool=tool_of(r.parser_id),
                    scan_short_id=scan.short_id if scan else "?",
                    parser_id=r.parser_id,
                    locator=r.locator,
                    evidence_path=ev.path if ev else None,
                    argv=list(scan.argv) if scan else [],
                    observed_at=r.observed_at,
                )
            )
        return out

    def set_status(self, finding_id: str, new: str, note: str = "") -> FindingStatusChange:
        sid = normalize_finding_id(finding_id)
        if new not in STATUSES:
            raise InputError(
                _("Durum şunlardan biri olmalı: {v0}").format(v0=", ".join(STATUSES)), code="E1015"
            )
        if new in NOTE_REQUIRED and not note.strip():
            raise InputError(
                _("'{new}' için bir not zorunlu.").format(new=new),
                why=_(
                    "Yanlış pozitif ve kabul edilen risk kararlarının gerekçesi raporda görünür."
                ),
                fix=_('orbis findings status {sid} {new} --note "…"').format(sid=sid, new=new),
                code="E1016",
            )
        actor = getpass.getuser()

        def fn(s: Session) -> FindingStatusChange:
            f = s.scalar(select(Finding).where(Finding.short_id == sid))
            if f is None:
                raise InputError(_("Bulgu bulunamadı: {sid}").format(sid=sid), code="E1010")
            if not can_transition(f.status, new):
                allowed = ", ".join(sorted(TRANSITIONS.get(f.status, frozenset()))) or "(yok)"
                raise InputError(
                    _("{sid}: {status} → {new} geçişi yok.").format(
                        sid=sid, status=f.status, new=new
                    ),
                    fix=_("{status} durumundan izinli geçişler: {allowed}").format(
                        status=f.status, allowed=allowed
                    ),
                    code="E1016",
                )
            change = FindingStatusChange(
                finding_id=f.id,
                old_status=f.status,
                new_status=new,
                actor=actor,
                note=note,
                created_at=utcnow(),
            )
            s.add(change)
            f.status = new
            FindingRepository(s).recompute_confidence(f)
            s.flush()
            s.expunge(change)
            return change

        change = self.db.write(fn)
        self.audit.write(
            "finding.status_changed",
            finding=sid,
            old=change.old_status,
            new=change.new_status,
            actor=actor,
            note=note,
        )
        return change
