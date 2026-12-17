"""ReportService: workspace içeriğini paylaşılabilir belgeye dönüştürür (spec 5.10)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from orbis import __version__
from orbis.core.exceptions import InputError
from orbis.core.models.ids import utcnow
from orbis.core.services.diff import DiffService
from orbis.core.services.scope import ScopeService
from orbis.i18n import _
from orbis.intelligence.correlation import describe
from orbis.intelligence.diff import DiffStatus, entity_label, summary_text
from orbis.intelligence.findings import SEVERITIES
from orbis.reporting import html as html_report
from orbis.reporting import markdown as md_report
from orbis.reporting import model as rm
from orbis.reporting.markdown import digest, shorten_command
from orbis.reporting.model import ReportModel
from orbis.scope.rules import RuleAction
from orbis.security.audit import AuditLog
from orbis.security.redaction import redact_argv
from orbis.storage.database import Database
from orbis.storage.repositories.correlation import CorrelationRepository
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import (
    Endpoint,
    EntityObservation,
    Evidence,
    Finding,
    Host,
    ObservationRow,
    Report,
    Scan,
    Service,
    Technology,
)
from orbis.workspace.layout import WorkspaceLayout, safe_join

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SUPPORTED_FORMATS = ("md", "html", "json")
FORMAT_ALIASES = {"markdown": "md", "htm": "html"}


@dataclass(frozen=True)
class ReportResult:
    path: Path
    format: str
    sha256: str
    copy: Path | None = None


def render(model: ReportModel, fmt: str) -> str:
    if fmt == "md":
        return md_report.render(model)
    if fmt == "html":
        return html_report.render(model)
    return model.model_dump_json(indent=2) + "\n"


_HOSTS = TypeAdapter(list[rm.Host])
_FINDINGS = TypeAdapter(list[rm.Finding])
_SCANS = TypeAdapter(list[rm.ScanItem])
_EVIDENCE = TypeAdapter(list[rm.EvidenceFile])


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
        output: Path | None = None,
        diff: tuple[list[str], list[str]] | None = None,
    ) -> ReportResult:
        """Raporu ``reports/<ad>.<biçim>`` olarak yazar.

        ``workflow``: rapor bir workflow çalışmasından üretiliyorsa o çalışmanın özeti
        (``{"run", "workflow", "tasks": [{"task", "status", "attempts", "scan", "reason"}]}``).
        ``output``: ek bir kopya (var olan dosyanın üzerine yazılmaz). ``diff``: Değişiklikler
        bölümünde karşılaştırılacak taramalar (varsayılan: son iki çalışma)."""
        fmt = FORMAT_ALIASES.get(fmt.lower(), fmt.lower())
        if fmt not in SUPPORTED_FORMATS:
            raise InputError(
                _("Desteklenmeyen rapor biçimi: {fmt}").format(fmt=fmt),
                fix=_("Desteklenenler: md, html, json."),
            )
        stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
        base = name or f"rapor-{stamp}"
        if base.endswith(f".{fmt}"):
            base = base[: -len(fmt) - 1]
        if not _NAME_RE.match(base) or ".." in base:
            raise InputError(
                _("Geçersiz rapor adı: {base!r}").format(base=base),
                why=_(
                    "Rapor yalnızca workspace/reports altına, düz bir dosya adıyla yazılır (T4)."
                ),
                code="E1008",
            )
        if output is not None and (output.exists() or output.is_symlink()):
            raise InputError(
                _("Çıktı dosyası zaten var: {output}").format(output=output),
                why=_("Rapor kopyası var olan bir dosyanın üzerine yazılmaz."),
                fix=_("Başka bir --output yolu verin veya dosyayı kendiniz taşıyın."),
                code="E1017",
            )
        self.layout.reports_dir.mkdir(parents=True, exist_ok=True)
        path = safe_join(self.layout.reports_dir, f"{base}.{fmt}")

        model = self.build_model(workflow=workflow, diff=diff)
        text = render(model, fmt)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        sha = digest(text)
        rel = str(path.relative_to(self.layout.root))
        filters: dict[str, Any] = {}
        if diff is not None:
            filters["diff"] = {"old": diff[0], "new": diff[1]}
        if output is not None:
            # "x": yarış durumunda bile var olan dosya ezilmez.
            with output.open("x", encoding="utf-8") as fh:
                fh.write(text)
            output.chmod(0o600)
            filters["copy"] = str(output)
        self.db.write(lambda s: s.add(Report(format=fmt, path=rel, sha256=sha, filters=filters)))
        self.audit.write(
            "report.generated",
            format=fmt,
            path=rel,
            sha256=sha,
            **({"copy": str(output)} if output is not None else {}),
        )
        return ReportResult(path, fmt, sha, copy=output)

    # ------------------------------------------------------------------ veri
    def build_model(
        self,
        workflow: dict[str, Any] | None = None,
        diff: tuple[list[str], list[str]] | None = None,
    ) -> ReportModel:
        """Workspace'in rapor modeli; tüm metinler model sınırında temizlenip maskelenir."""
        return ReportModel.model_validate(self._context(diff) | {"workflow": workflow})

    def _context(self, diff: tuple[list[str], list[str]] | None = None) -> dict[str, Any]:
        sf = self.scope.load()
        root = str(self.layout.root.resolve())
        changes = self._changes(diff)
        # Son çalışmada REMOVED/UNVERIFIED olan varlıklar tablolarda da işaretlenir;
        # envanter son bilinen durumu tutar, rapor bunu bayat olarak göstermeli.
        stale = changes["stale"] if changes else {}
        with self.db.session() as s:
            repo = InventoryRepository(s)
            scans, evidence = self._scans_evidence(s)
            src = self._sources(s)
            hosts_ctx, endpoints, linked, n_services = self._hosts(s, stale, scans, src)
            orphans = [_ep_ctx(e, stale) for e in endpoints if e.id not in linked]
            discoveries: list[dict[str, Any]] = []
            for e in endpoints:
                rows = src["endpoint"].get(e.id, [])
                if not rows:
                    continue
                row = rows[-1]
                scan = scans.get(row.scan_id)
                ev = evidence.get(row.evidence_id) if row.evidence_id else None
                discoveries.append(
                    {
                        "id": f"D-{len(discoveries) + 1:04d}",
                        "url": e.url,
                        "status_code": e.status_code,
                        "redirect_to": e.redirect_to,
                        "parser": row.parser_id,
                        "evidence": _evidence_ref(scan, ev, row.locator, root),
                    }
                )
            techs = repo.technologies()
            findings_ctx = self._findings(s, root, scans, evidence)
            scans_ctx, evidence_files = _scan_items(scans, evidence, root)

        auth = sf.authorization
        return {
            "workspace": self.layout.name,
            "generated_at": utcnow(),
            "platform_version": __version__,
            "scope_includes": [
                {"id": r.id, "value": r.value} for r in sf.rules if r.action is RuleAction.INCLUDE
            ],
            "scope_excludes": [
                {"id": r.id, "value": r.value} for r in sf.rules if r.action is RuleAction.EXCLUDE
            ],
            "authorization": (
                {"reference": auth.reference, "valid_until": auth.valid_until}
                if auth.reference
                else None
            ),
            "summary": {
                "hosts": len(hosts_ctx),
                "services": n_services,
                "endpoints": len(endpoints),
                "technologies": len(techs),
                "scans": len(scans),
                "findings": _finding_summary(findings_ctx),
                "findings_by_severity": _severity_counts(findings_ctx),
                "changes": changes["summary"] if changes else None,
            },
            "changes": ({k: v for k, v in changes.items() if k != "stale"} if changes else None),
            "hosts": hosts_ctx,
            "orphan_endpoints": orphans,
            "discoveries": discoveries,
            "findings": findings_ctx,
            "scans": scans_ctx,
            "evidence_files": evidence_files,
        }

    # ---------------------------------------------------- bölümler (TUI ve tam rapor ortak)
    def summary(self) -> rm.Summary:
        """Raporun özet bölümü, tüm modeli kurmadan (sayımlar SQL ile; tam modelle aynı)."""
        changes = self._changes(None)
        with self.db.session() as s:

            def count(q: Any) -> int:
                return int(s.scalar(q) or 0)

            severities = [{"severity": x} for x in s.scalars(select(Finding.severity))]
            data = {
                "hosts": count(select(func.count()).select_from(Host)),
                "services": count(select(func.count()).select_from(Service)),
                "endpoints": count(select(func.count()).select_from(Endpoint)),
                "technologies": count(
                    select(func.count())
                    .select_from(Technology)
                    .join(Endpoint, Endpoint.id == Technology.endpoint_id)
                ),
                "scans": count(select(func.count()).select_from(Scan)),
                "findings": _finding_summary(severities),
                "findings_by_severity": _severity_counts(severities),
                "changes": changes["summary"] if changes else None,
            }
        return rm.Summary.model_validate(data)

    def hosts_section(self) -> list[rm.Host]:
        """Host → servis → uç nokta ağacı (raporun ``hosts`` bölümüyle aynı)."""
        changes = self._changes(None)
        stale = changes["stale"] if changes else {}
        with self.db.session() as s:
            scans, _evidence = self._scans_evidence(s)
            src = self._sources(s, ("service",))
            hosts_ctx, *_ = self._hosts(s, stale, scans, src)
        return _HOSTS.validate_python(hosts_ctx)

    def findings_section(self) -> list[rm.Finding]:
        """Bulgular ve kanıt başvuruları (raporun ``findings`` bölümüyle aynı)."""
        root = str(self.layout.root.resolve())
        with self.db.session() as s:
            scans, evidence = self._scans_evidence(s)
            ctx = self._findings(s, root, scans, evidence)
        return _FINDINGS.validate_python(ctx)

    def scans_section(self) -> tuple[list[rm.ScanItem], list[rm.EvidenceFile]]:
        root = str(self.layout.root.resolve())
        with self.db.session() as s:
            scans, evidence = self._scans_evidence(s)
            items, files = _scan_items(scans, evidence, root)
        return _SCANS.validate_python(items), _EVIDENCE.validate_python(files)

    @staticmethod
    def _scans_evidence(s: Session) -> tuple[dict[str, Scan], dict[str, Evidence]]:
        scans = {sc.id: sc for sc in s.scalars(select(Scan).order_by(Scan.short_id))}
        evidence = {e.id: e for e in s.scalars(select(Evidence).order_by(Evidence.path))}
        return scans, evidence

    def _hosts(
        self,
        s: Session,
        stale: dict[str, str],
        scans: dict[str, Scan],
        src: dict[str, dict[str, list[_Src]]],
    ) -> tuple[list[dict[str, Any]], Sequence[Endpoint], set[str], int]:
        repo = InventoryRepository(s)
        corr = CorrelationRepository(s)
        merged_into, aliases = repo.host_aliases()
        hosts_ctx: list[dict[str, Any]] = []
        n_services = 0
        linked: set[str] = set()
        # Tek sorgu (Faz 7 dal 6): tüm uç noktalar URL sırasıyla; servis başına yol sırası
        endpoints = repo.endpoints()
        by_service: dict[str, list[Endpoint]] = defaultdict(list)
        for e in endpoints:
            if e.service_id:
                by_service[e.service_id].append(e)
        for group in by_service.values():
            group.sort(key=lambda e: e.path)
        for h in repo.hosts():
            services_ctx = []
            for svc in sorted(h.services, key=lambda x: (x.transport, x.port)):
                n_services += 1
                eps = by_service.get(svc.id, [])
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
        return hosts_ctx, endpoints, linked, n_services

    def _changes(self, pair: tuple[list[str], list[str]] | None = None) -> dict[str, Any] | None:
        """İki çalışma arasındaki farklar (Ek E §4); UNCHANGED satırlar gösterilmez.
        ``pair`` verilmezse son iki çalışma; verilirse hatalı kimlik kullanıcıya bildirilir."""
        diffs = DiffService(self.db)
        if pair is not None:
            old, new = pair
        else:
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

    def _findings(
        self,
        s: Session,
        root: str,
        scans: dict[str, Scan],
        evidence_by_id: dict[str, Evidence],
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        rank = {sev: i for i, sev in enumerate(reversed(SEVERITIES))}
        items = sorted(
            s.scalars(select(Finding).options(selectinload(Finding.changes))),
            key=lambda f: (rank.get(f.severity, 99), f.short_id),
        )
        # Bulgu kaynakları tek sorguda (FindingRepository.sources ile aynı sıra)
        sources: dict[str, list[_Src]] = defaultdict(list)
        q = (
            select(
                EntityObservation.entity_id,
                ObservationRow.scan_id,
                ObservationRow.evidence_id,
                ObservationRow.locator,
                ObservationRow.parser_id,
                ObservationRow.created_at,
            )
            .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
            .where(EntityObservation.entity_type == "finding")
            .order_by(ObservationRow.observed_at, ObservationRow.created_at)
        )
        for fid, scan_id, ev_id, locator, parser_id, created in s.execute(q):
            sources[fid].append(_Src(scan_id, ev_id, locator, parser_id, created))
        for f in items:
            evidence = []
            for row in sources.get(f.id, []):
                scan = scans.get(row.scan_id)
                ev = evidence_by_id.get(row.evidence_id) if row.evidence_id else None
                evidence.append(_evidence_ref(scan, ev, row.locator, root))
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

    def _sources(
        self, s: Session, kinds: tuple[str, ...] = ("service", "endpoint")
    ) -> dict[str, dict[str, list[_Src]]]:
        """Servis ve uç nokta kaynakları: yalnızca gereken sütunlar (gözlem nitelikleri
        belleğe alınmaz; büyük workspace'te bellek zirvesinin ana kaynağıydı)."""
        out: dict[str, dict[str, list[_Src]]] = defaultdict(lambda: defaultdict(list))
        q = (
            select(
                EntityObservation.entity_type,
                EntityObservation.entity_id,
                ObservationRow.scan_id,
                ObservationRow.evidence_id,
                ObservationRow.locator,
                ObservationRow.parser_id,
                ObservationRow.created_at,
            )
            .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
            .where(EntityObservation.entity_type.in_(kinds))
            .order_by(ObservationRow.created_at)
        )
        for etype, eid, scan_id, ev_id, locator, parser_id, created in s.execute(q):
            out[etype][eid].append(_Src(scan_id, ev_id, locator, parser_id, created))
        return out


class _Src(NamedTuple):
    """Rapor için bir kaynak gözlemin yalnızca gereken alanları."""

    scan_id: str
    evidence_id: str | None
    locator: str
    parser_id: str
    created_at: datetime | None


def _scan_items(
    scans: dict[str, Scan], evidence: dict[str, Evidence], root: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items = [
        {
            "short_id": sc.short_id,
            "created_at": sc.created_at,
            "tool": f"{sc.tool_id} {sc.tool_version or ''}".strip(),
            "command": _command(sc.argv, root),
            "state": sc.state,
            "parse_status": sc.parse_status,
        }
        for sc in scans.values()
    ]
    files = [
        {
            "path": ev.path,
            "sha256": ev.sha256,
            "size": ev.size,
            "media_type": ev.media_type,
            "role": ev.role,
            "scan": scans[ev.scan_id].short_id if ev.scan_id in scans else "?",
        }
        for ev in evidence.values()
    ]
    return items, files


def _command(argv: list[str] | None, root: str) -> str | None:
    """Maskelenmiş, yerel yolları kısaltılmış komut (paylaşılabilir belge, T6)."""
    if not argv:
        return None
    return shorten_command(redact_argv([str(a) for a in argv]), root)


def _evidence_ref(
    scan: Scan | None, ev: Evidence | None, locator: str | None, root: str
) -> dict[str, Any]:
    return {
        "tool": scan.tool_id if scan else "?",
        "scan": scan.short_id if scan else "?",
        "path": ev.path if ev else "?",
        "sha256": ev.sha256 if ev else None,
        "locator": locator,
        "command": _scan_command(scan, root) if scan else None,
    }


_COMMANDS: dict[tuple[str, str], str | None] = {}


def _scan_command(scan: Scan, root: str) -> str | None:
    """Taramanın maskelenmiş komutu; her kanıt başvurusunda yeniden hesaplanmaz (aynı tarama
    binlerce kanıtta geçer). Bir taramanın komutu kaydedildikten sonra değişmez."""
    key = (scan.id, root)
    if key not in _COMMANDS:
        if len(_COMMANDS) > 4096:
            _COMMANDS.clear()
        _COMMANDS[key] = _command(scan.argv, root)
    return _COMMANDS[key]


def _severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = {sev: 0 for sev in reversed(SEVERITIES)}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    return counts


def _finding_summary(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "0"
    counts: dict[str, int] = defaultdict(int)
    for f in findings:
        counts[f["severity"]] += 1
    parts = [f"{counts[sev]} {sev}" for sev in reversed(SEVERITIES) if counts[sev]]
    return f"{len(findings)} ({', '.join(parts)})"


def _fmt_sources(rows: list[_Src], scans: dict[str, Scan]) -> str:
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
