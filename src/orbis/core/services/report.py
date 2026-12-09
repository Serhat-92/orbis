"""ReportService: workspace içeriğini paylaşılabilir belgeye dönüştürür (spec 5.10)."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.core.exceptions import InputError
from orbis.core.models.ids import utcnow
from orbis.core.services.diff import DiffService
from orbis.core.services.scope import ScopeService
from orbis.intelligence.correlation import describe
from orbis.intelligence.diff import DiffStatus, entity_label, summary_text
from orbis.intelligence.findings import SEVERITIES
from orbis.reporting.markdown import command_code, digest, render
from orbis.scope.rules import RuleAction
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.correlation import CorrelationRepository
from orbis.storage.repositories.findings import FindingRepository
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import (
    EntityObservation,
    Evidence,
    Finding,
    ObservationRow,
    Report,
    Scan,
)
from orbis.workspace.layout import WorkspaceLayout, safe_join

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SUPPORTED_FORMATS = ("md",)
FORMAT_ALIASES = {"markdown": "md"}


@dataclass(frozen=True)
class ReportResult:
    path: Path
    format: str
    sha256: str


class ReportService:
    def __init__(
        self, layout: WorkspaceLayout, db: Database, scope: ScopeService, audit: AuditLog
    ) -> None:
        self.layout = layout
        self.db = db
        self.scope = scope
        self.audit = audit

    def generate(
        self,
        fmt: str = "md",
        name: str | None = None,
        workflow: dict[str, Any] | None = None,
    ) -> ReportResult:
        """``workflow``: rapor bir workflow çalışmasından üretiliyorsa o çalışmanın özeti
        (``{"run", "workflow", "tasks": [{"task", "status", "attempts", "scan", "reason"}]}``)."""
        fmt = FORMAT_ALIASES.get(fmt.lower(), fmt.lower())
        if fmt not in SUPPORTED_FORMATS:
            raise InputError(
                f"Desteklenmeyen rapor biçimi: {fmt}",
                fix="Faz 2: md. HTML ve JSON Faz 5'te.",
            )
        stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
        base = name or f"rapor-{stamp}"
        if base.endswith(f".{fmt}"):
            base = base[: -len(fmt) - 1]
        if not _NAME_RE.match(base) or ".." in base:
            raise InputError(
                f"Geçersiz rapor adı: {base!r}",
                why="Rapor yalnızca workspace/reports altına, düz bir dosya adıyla yazılır (T4).",
                code="E1008",
            )
        self.layout.reports_dir.mkdir(parents=True, exist_ok=True)
        path = safe_join(self.layout.reports_dir, f"{base}.{fmt}")

        context = self._context()
        context["workflow"] = workflow
        text = render(context)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        sha = digest(text)
        rel = str(path.relative_to(self.layout.root))
        self.db.write(lambda s: s.add(Report(format=fmt, path=rel, sha256=sha, filters={})))
        self.audit.write("report.generated", format=fmt, path=rel, sha256=sha)
        return ReportResult(path, fmt, sha)

    # ------------------------------------------------------------------ veri
    def _context(self) -> dict[str, Any]:
        sf = self.scope.load()
        root = str(self.layout.root.resolve())
        changes = self._changes()
        # Son çalışmada REMOVED/UNVERIFIED olan varlıklar tablolarda da işaretlenir;
        # envanter son bilinen durumu tutar, rapor bunu bayat olarak göstermeli.
        stale = changes["stale"] if changes else {}
        with self.db.session() as s:
            repo = InventoryRepository(s)
            scans = {sc.id: sc for sc in s.scalars(select(Scan).order_by(Scan.short_id))}
            evidence = {e.id: e for e in s.scalars(select(Evidence))}
            src = self._sources(s)
            corr = CorrelationRepository(s)
            merged_into, aliases = repo.host_aliases()

            hosts_ctx: list[dict[str, Any]] = []
            n_services = 0
            linked: set[str] = set()
            for h in repo.hosts():
                services_ctx = []
                for svc in sorted(h.services, key=lambda x: (x.transport, x.port)):
                    n_services += 1
                    eps = repo.endpoints_for_service(svc.id)
                    linked.update(e.id for e in eps)
                    services_ctx.append(
                        {
                            "transport": svc.transport,
                            "port": svc.port,
                            "name": svc.name or "?",
                            "product_version": " ".join(x for x in (svc.product, svc.version) if x)
                            or None,
                            "sources": _fmt_sources(src["service"].get(svc.id, []), scans),
                            "first_seen": svc.first_seen,
                            "stale": stale.get(f"{h.ip}:{svc.transport}/{svc.port}"),
                            "endpoints": [_ep_ctx(e, stale) for e in eps],
                            "conflicts": [
                                describe(v) for v in corr.service_views(svc).values() if v.conflict
                            ]
                            if svc.conflicts
                            else [],
                        }
                    )
                hosts_ctx.append(
                    {
                        "ip": h.ip,
                        "hostnames": h.hostnames or [],
                        "scope_status": h.scope_status,
                        "merged_into": merged_into.get(h.ip),
                        "aliases": aliases.get(h.ip, []),
                        "services": services_ctx,
                    }
                )

            endpoints = repo.endpoints()
            orphans = [_ep_ctx(e, stale) for e in endpoints if e.id not in linked]
            discoveries = []
            for e in endpoints:
                rows = src["endpoint"].get(e.id, [])
                if not rows:
                    continue
                row = rows[-1]
                scan = scans.get(row.scan_id)
                ev = evidence.get(row.evidence_id) if row.evidence_id else None
                discoveries.append(
                    {
                        "url": e.url,
                        "status_code": e.status_code,
                        "redirect_to": e.redirect_to,
                        "tool": scan.tool_id if scan else "?",
                        "scan": scan.short_id if scan else "?",
                        "parser": row.parser_id,
                        "evidence": ev.path if ev else "?",
                        "locator": row.locator,
                        "command": command_code(scan.argv, root) if scan else None,
                    }
                )
            techs = repo.technologies()
            findings_ctx = self._findings(s, root)

        auth = sf.authorization
        return {
            "workspace": self.layout.name,
            "generated_at": utcnow(),
            "scope_includes": [r for r in sf.rules if r.action is RuleAction.INCLUDE],
            "scope_excludes": [r for r in sf.rules if r.action is RuleAction.EXCLUDE],
            "authorization_reference": auth.reference or None,
            "authorization_valid_until": auth.valid_until,
            "summary": {
                "hosts": len(hosts_ctx),
                "services": n_services,
                "endpoints": len(endpoints),
                "technologies": len(techs),
                "scans": len(scans),
                "findings": _finding_summary(findings_ctx),
                "changes": changes["summary"] if changes else None,
            },
            "changes": changes,
            "hosts": hosts_ctx,
            "orphan_endpoints": orphans,
            "discoveries": discoveries,
            "findings": findings_ctx,
            "scans": [
                {
                    "short_id": sc.short_id,
                    "created_at": sc.created_at,
                    "tool": f"{sc.tool_id} {sc.tool_version or ''}".strip(),
                    "command": command_code(sc.argv, root) if sc.argv else None,
                    "state": sc.state,
                    "parse_status": sc.parse_status,
                }
                for sc in scans.values()
            ],
        }

    def _changes(self) -> dict[str, Any] | None:
        """Son iki çalışma arasındaki farklar (Ek E §4); UNCHANGED satırlar gösterilmez."""
        diffs = DiffService(self.db)
        try:
            old, new = diffs.last_runs()
        except InputError:
            return None
        result = diffs.compare(old, new)
        return {
            "old": result.old_label,
            "new": result.new_label,
            "summary": summary_text(result, include_unchanged=False),
            "stale": {
                e.key: e.status.value
                for e in result.entries
                if e.status in (DiffStatus.REMOVED, DiffStatus.UNVERIFIED)
            },
            "entries": [
                {
                    "status": e.status.value,
                    "entity": entity_label(e.kind, e.key),
                    "detail": e.detail,
                }
                for e in result.entries
                if e.status is not DiffStatus.UNCHANGED
            ],
        }

    def _findings(self, s: Session, root: str) -> list[dict[str, Any]]:
        repo = FindingRepository(s, rules=[])
        out: list[dict[str, Any]] = []
        rank = {sev: i for i, sev in enumerate(reversed(SEVERITIES))}
        items = sorted(
            s.scalars(select(Finding)), key=lambda f: (rank.get(f.severity, 99), f.short_id)
        )
        for f in items:
            evidence = []
            for row in repo.sources(f.id):
                scan = s.get(Scan, row.scan_id)
                ev = s.get(Evidence, row.evidence_id) if row.evidence_id else None
                evidence.append(
                    {
                        "tool": scan.tool_id if scan else "?",
                        "scan": scan.short_id if scan else "?",
                        "path": ev.path if ev else "?",
                        "locator": row.locator,
                        "command": command_code(scan.argv, root) if scan and scan.argv else None,
                    }
                )
            last = f.changes[-1] if f.changes else None
            out.append(
                {
                    "id": f.short_id,
                    "severity": f.severity,
                    "title": f.title,
                    "location": f.location,
                    "confidence": f.confidence,
                    "status": f.status,
                    "note": last.note if last and last.note else None,
                    "description": f.description or None,
                    "evidence": evidence,
                }
            )
        return out

    def _sources(self, s: Session) -> dict[str, dict[str, list[ObservationRow]]]:
        out: dict[str, dict[str, list[ObservationRow]]] = defaultdict(lambda: defaultdict(list))
        q = (
            select(EntityObservation.entity_type, EntityObservation.entity_id, ObservationRow)
            .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
            .order_by(ObservationRow.created_at)
        )
        for etype, eid, row in s.execute(q):
            out[etype][eid].append(row)
        return out


def _finding_summary(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "0"
    counts: dict[str, int] = defaultdict(int)
    for f in findings:
        counts[f["severity"]] += 1
    parts = [f"{counts[sev]} {sev}" for sev in reversed(SEVERITIES) if counts[sev]]
    return f"{len(findings)} ({', '.join(parts)})"


def _fmt_sources(rows: list[ObservationRow], scans: dict[str, Scan]) -> str:
    by_tool: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        sc = scans.get(r.scan_id)
        if sc and f"#{sc.short_id}" not in by_tool[sc.tool_id]:
            by_tool[sc.tool_id].append(f"#{sc.short_id}")
    return ", ".join(f"{tool} ({', '.join(ids)})" for tool, ids in by_tool.items()) or "—"


def _ep_ctx(e: Any, stale: dict[str, str] | None = None) -> dict[str, Any]:
    techs = sorted(f"{t.name} {t.version}" if t.version else t.name for t in (e.technologies or []))
    return {
        "url": e.url,
        "stale": (stale or {}).get(e.url),
        "status_code": e.status_code,
        "content_length": e.content_length,
        "title": e.title,
        "technologies": ", ".join(techs) or None,
    }
