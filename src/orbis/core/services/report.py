"""ReportService: workspace içeriğini paylaşılabilir belgeye dönüştürür (spec 5.10)."""

from __future__ import annotations

import hashlib
import re
import shutil
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import TypeAdapter
from sqlalchemy import case, func, select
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
from orbis.reporting.markdown import shorten_command
from orbis.reporting.model import ReportModel, stream_json, validated_fields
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


def stream(fields: Mapping[str, Any], fmt: str) -> Iterator[str]:
    """``render`` ile aynı çıktı, parça parça; ``fields`` büyük listeler için ``Lazy`` taşır."""
    if fmt == "md":
        return md_report.stream(validated_fields(fields))
    if fmt == "html":
        return html_report.stream(validated_fields(fields))
    return stream_json(fields)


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
        base = name if name is not None else f"report-{stamp}"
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

        # Akışlı yazım (Faz 7 dal 6): büyük bölümler öğe öğe üretilir; çıktı build_model() +
        # render() ile bayt bayt aynıdır (tests/unit/test_report_formats.py).
        hasher = hashlib.sha256()
        with self.db.session() as s, path.open("w", encoding="utf-8") as fh:
            path.chmod(0o600)
            for chunk in stream(self._stream_fields(s, diff, workflow), fmt):
                fh.write(chunk)
                hasher.update(chunk.encode("utf-8"))
        sha = hasher.hexdigest()
        rel = str(path.relative_to(self.layout.root))
        filters: dict[str, Any] = {}
        if diff is not None:
            filters["diff"] = {"old": diff[0], "new": diff[1]}
        if output is not None:
            # "x": yarış durumunda bile var olan dosya ezilmez.
            with output.open("x", encoding="utf-8") as out, path.open(encoding="utf-8") as src:
                shutil.copyfileobj(src, out)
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

    def _stream_fields(
        self,
        s: Session,
        diff: tuple[list[str], list[str]] | None,
        workflow: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Rapor alanları; büyük listeler ``Lazy`` (öğe yazılırken kurulur ve doğrulanır).
        Küçük alanlar ``_context`` ile aynı yoldan; özet sayıları liste kurulmadan bilinir."""
        sf = self.scope.load()
        root = str(self.layout.root.resolve())
        changes = self._changes(diff)
        stale = changes["stale"] if changes else {}
        repo = InventoryRepository(s)
        corr = CorrelationRepository(s)
        scans, evidence = self._scans_evidence(s)
        src = self._sources(s)
        merged_into, aliases = repo.host_aliases()
        endpoints = self._endpoint_rows(s)
        by_service = _by_service(endpoints)
        hosts = repo.hosts()
        service_ids = {svc.id for h in hosts for svc in h.services}
        linked = {e.id for e in endpoints if e.service_id in service_ids}
        orphan_eps = [e for e in endpoints if e.id not in linked]
        with_source = [e for e in endpoints if src["endpoint"].get(e.id)]
        severities = [{"severity": x} for x in s.scalars(select(Finding.severity))]
        n_techs = int(
            s.scalar(
                select(func.count())
                .select_from(Technology)
                .join(Endpoint, Endpoint.id == Technology.endpoint_id)
            )
            or 0
        )
        scans_ctx, evidence_files = _scan_items(scans, evidence, root)

        def host_items() -> Iterator[rm.Host]:
            for h in hosts:
                yield rm.Host.model_validate(
                    _host_ctx(h, by_service, stale, scans, src, corr, merged_into, aliases)
                )

        def orphan_items() -> Iterator[rm.Endpoint]:
            for e in orphan_eps:
                yield rm.Endpoint.model_validate(_ep_ctx(e, stale))

        def discovery_items() -> Iterator[rm.Discovery]:
            for n, e in enumerate(with_source, start=1):
                row = src["endpoint"][e.id][-1]
                scan = scans.get(row.scan_id)
                ev = evidence.get(row.evidence_id) if row.evidence_id else None
                yield rm.Discovery.model_validate(
                    {
                        "id": f"D-{n:04d}",
                        "url": e.url,
                        "status_code": e.status_code,
                        "redirect_to": e.redirect_to,
                        "parser": row.parser_id,
                        "evidence": _evidence_ref(scan, ev, row.locator, root),
                    }
                )

        def finding_items() -> Iterator[rm.Finding]:
            for f in self._finding_items(s, root, scans, evidence):
                yield rm.Finding.model_validate(f)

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
                "hosts": len(hosts),
                "services": len(service_ids),
                "endpoints": len(endpoints),
                "technologies": n_techs,
                "scans": len(scans),
                "findings": _finding_summary(severities),
                "findings_by_severity": _severity_counts(severities),
                "changes": changes["summary"] if changes else None,
            },
            "workflow": workflow,
            "changes": ({k: v for k, v in changes.items() if k != "stale"} if changes else None),
            "hosts": rm.Lazy(len(hosts), host_items),
            "orphan_endpoints": rm.Lazy(len(orphan_eps), orphan_items),
            "discoveries": rm.Lazy(len(with_source), discovery_items),
            "findings": rm.Lazy(len(severities), finding_items),
            "scans": scans_ctx,
            "evidence_files": evidence_files,
        }

    # ---------------------------------------------------- bölümler (TUI ve tam rapor ortak)
    def summary(self, *, changes: bool = True) -> rm.Summary:
        """Raporun özet bölümü, tüm modeli kurmadan (sayımlar SQL ile; tam modelle aynı).
        ``changes=False``: son iki çalışmanın farkı hesaplanmaz (``changes`` boş); TUI bu
        satırı ayrıca yükler (``ViewService.changes_summary``), pano beklemez."""
        diff = self._changes(None) if changes else None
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
                "changes": diff["summary"] if diff else None,
            }
        return rm.Summary.model_validate(data)

    def finding_count(self) -> int:
        with self.db.session() as s:
            return int(s.scalar(select(func.count()).select_from(Finding)) or 0)

    def hosts_section(
        self,
        limit: int | None = None,
        offset: int = 0,
        stale: dict[str, str] | None = None,
    ) -> list[rm.Host]:
        """Host → servis → uç nokta ağacı (raporun ``hosts`` bölümüyle aynı). ``limit`` /
        ``offset``: aynı sıradan bir sayfa (TUI); ``stale``: hesaplanmış bayat işaretleri."""
        if stale is None:
            changes = self._changes(None)
            stale = changes["stale"] if changes else {}
        with self.db.session() as s:
            scans, _evidence = self._scans_evidence(s)
            repo = InventoryRepository(s)
            hosts = repo.hosts(limit, offset)
            service_ids = [svc.id for h in hosts for svc in h.services]
            paged = limit is not None or offset > 0
            src = self._sources(s, ("service",), service_ids if paged else None)
            endpoints = self._endpoint_rows(s, service_ids if paged else None)
            by_service = _by_service(endpoints)
            corr = CorrelationRepository(s)
            merged_into, aliases = repo.host_aliases()
            ctx = [
                _host_ctx(h, by_service, stale, scans, src, corr, merged_into, aliases)
                for h in hosts
            ]
        return _HOSTS.validate_python(ctx)

    def findings_section(
        self, limit: int | None = None, offset: int = 0, finding_id: str | None = None
    ) -> list[rm.Finding]:
        """Bulgular ve kanıt başvuruları (raporun ``findings`` bölümüyle aynı); ``limit`` /
        ``offset`` aynı sıradan bir sayfa, ``finding_id`` tek bulgu."""
        root = str(self.layout.root.resolve())
        with self.db.session() as s:
            scans, evidence = self._scans_evidence(s)
            ctx = list(self._finding_items(s, root, scans, evidence, limit, offset, finding_id))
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
    ) -> tuple[list[dict[str, Any]], list[_Ep], set[str], int]:
        repo = InventoryRepository(s)
        corr = CorrelationRepository(s)
        merged_into, aliases = repo.host_aliases()
        hosts_ctx: list[dict[str, Any]] = []
        n_services = 0
        linked: set[str] = set()
        endpoints = self._endpoint_rows(s)
        by_service = _by_service(endpoints)
        for h in repo.hosts():
            n_services += len(h.services)
            for svc in h.services:
                linked.update(e.id for e in by_service.get(svc.id, []))
            hosts_ctx.append(
                _host_ctx(h, by_service, stale, scans, src, corr, merged_into, aliases)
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
        return list(self._finding_items(s, root, scans, evidence_by_id))

    def _finding_items(
        self,
        s: Session,
        root: str,
        scans: dict[str, Scan],
        evidence_by_id: dict[str, Evidence],
        limit: int | None = None,
        offset: int = 0,
        finding_id: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        # Sıra: önem (yüksekten), sonra kısa kimlik; SQL'de (sayfa alınabilsin)
        rank = case(
            {sev: i for i, sev in enumerate(reversed(SEVERITIES))},
            value=Finding.severity,
            else_=99,
        )
        iq = select(Finding.id)
        if finding_id is not None:
            iq = iq.where(Finding.short_id == finding_id)
        ordered = list(s.scalars(iq.order_by(rank, Finding.short_id).limit(limit).offset(offset)))
        # Bulgular 2000'lik parçalarla (bellek bulgu sayısıyla büyümez); kaynaklar parça başına
        # tek sorguda (FindingRepository.sources ile aynı sıra)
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
        for start in range(0, len(ordered), 2000):
            chunk = ordered[start : start + 2000]
            by_id: dict[str, Finding] = {}
            sources: dict[str, list[_Src]] = defaultdict(list)
            for i in range(0, len(chunk), 500):
                part = chunk[i : i + 500]
                for f in s.scalars(
                    select(Finding)
                    .options(selectinload(Finding.changes))
                    .where(Finding.id.in_(part))
                ):
                    by_id[f.id] = f
                for fid, scan_id, ev_id, locator, parser_id, created in s.execute(
                    q.where(EntityObservation.entity_id.in_(part))
                ):
                    sources[fid].append(_Src(scan_id, ev_id, locator, parser_id, created))
            yield from self._finding_dicts(
                [by_id[x] for x in chunk if x in by_id], sources, scans, evidence_by_id, root
            )
            for f in by_id.values():
                s.expunge(f)

    @staticmethod
    def _finding_dicts(
        items: list[Finding],
        sources: dict[str, list[_Src]],
        scans: dict[str, Scan],
        evidence_by_id: dict[str, Evidence],
        root: str,
    ) -> Iterator[dict[str, Any]]:
        for f in items:
            evidence = []
            for row in sources.get(f.id, []):
                scan = scans.get(row.scan_id)
                ev = evidence_by_id.get(row.evidence_id) if row.evidence_id else None
                evidence.append(_evidence_ref(scan, ev, row.locator, root))
            last = f.changes[-1] if f.changes else None
            yield (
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

    def _sources(
        self,
        s: Session,
        kinds: tuple[str, ...] = ("service", "endpoint"),
        services: Sequence[str] | None = None,
    ) -> dict[str, dict[str, list[_Src]]]:
        """Rapor için kaynaklar, SQL'de özetlenmiş (gözlemler belleğe alınmaz):

        - servis: taramalar, ilk görüldükleri sıraya göre (``_fmt_sources`` yalnızca taramayı
          ve sırasını kullanır);
        - uç nokta: yalnızca en son gözlem (keşif listesindeki kanıt)."""
        out: dict[str, dict[str, list[_Src]]] = defaultdict(lambda: defaultdict(list))
        join = (ObservationRow, ObservationRow.id == EntityObservation.observation_id)
        if "service" in kinds:
            first = func.min(ObservationRow.created_at)
            q = (
                select(EntityObservation.entity_id, ObservationRow.scan_id, first)
                .join(*join)
                .where(EntityObservation.entity_type == "service")
                .group_by(EntityObservation.entity_id, ObservationRow.scan_id)
                .order_by(first)
            )
            parts = (
                [
                    q.where(EntityObservation.entity_id.in_(list(services[i : i + 500])))
                    for i in range(0, len(services), 500)
                ]
                if services is not None
                else [q]
            )
            for part in parts:
                for eid, scan_id, created in s.execute(part):
                    out["service"][eid].append(_Src(scan_id, None, "", "", created))
        if "endpoint" in kinds:
            # SQLite: MAX() ile seçilen satırın diğer sütunları da o satırdandır
            q2 = (
                select(
                    EntityObservation.entity_id,
                    ObservationRow.scan_id,
                    ObservationRow.evidence_id,
                    ObservationRow.locator,
                    ObservationRow.parser_id,
                    func.max(ObservationRow.created_at),
                )
                .join(*join)
                .where(EntityObservation.entity_type == "endpoint")
                .group_by(EntityObservation.entity_id)
            )
            for eid, scan_id, ev_id, locator, parser_id, created in s.execute(q2):
                out["endpoint"][eid].append(_Src(scan_id, ev_id, locator, parser_id, created))
        return out

    @staticmethod
    def _endpoint_rows(s: Session, services: Sequence[str] | None = None) -> list[_Ep]:
        """Uç noktalar URL sırasıyla, hafif demetler olarak (ORM nesnesi kurulmaz).
        ``services``: yalnızca bu servislerin uç noktaları (sayfa)."""
        if services is not None:
            out = [
                ep
                for i in range(0, len(services), 500)
                for ep in ReportService._endpoint_rows_where(
                    s, Endpoint.service_id.in_(list(services[i : i + 500]))
                )
            ]
            return sorted(out, key=lambda e: e.url)
        return ReportService._endpoint_rows_where(s, None)

    @staticmethod
    def _endpoint_rows_where(s: Session, cond: Any) -> list[_Ep]:
        techs: dict[str, list[_Tech]] = defaultdict(list)
        tq = select(Technology.endpoint_id, Technology.name, Technology.version)
        if cond is not None:
            tq = tq.join(Endpoint, Endpoint.id == Technology.endpoint_id).where(cond)
        for eid, name, version in s.execute(tq):
            techs[eid].append(_Tech(name, version))
        q = select(
            Endpoint.id,
            Endpoint.url,
            Endpoint.path,
            Endpoint.service_id,
            Endpoint.status_code,
            Endpoint.content_length,
            Endpoint.title,
            Endpoint.redirect_to,
        ).order_by(Endpoint.url)
        if cond is not None:
            q = q.where(cond)
        return [_Ep(*row, technologies=techs.get(row[0], [])) for row in s.execute(q)]


class _Tech(NamedTuple):
    name: str
    version: str | None


class _Ep(NamedTuple):
    id: str
    url: str
    path: str
    service_id: str | None
    status_code: int | None
    content_length: int | None
    title: str | None
    redirect_to: str | None
    technologies: list[_Tech]


class _Src(NamedTuple):
    """Rapor için bir kaynak gözlemin yalnızca gereken alanları."""

    scan_id: str
    evidence_id: str | None
    locator: str
    parser_id: str
    created_at: datetime | None


def _by_service(endpoints: Sequence[_Ep]) -> dict[str, list[_Ep]]:
    """Tek sorgu (Faz 7 dal 6): tüm uç noktalar URL sırasıyla; servis başına yol sırası."""
    out: dict[str, list[_Ep]] = defaultdict(list)
    for e in endpoints:
        if e.service_id:
            out[e.service_id].append(e)
    for group in out.values():
        group.sort(key=lambda e: e.path)
    return out


def _host_ctx(
    h: Host,
    by_service: dict[str, list[_Ep]],
    stale: dict[str, str],
    scans: dict[str, Scan],
    src: dict[str, dict[str, list[_Src]]],
    corr: CorrelationRepository,
    merged_into: dict[str, str],
    aliases: dict[str, list[str]],
) -> dict[str, Any]:
    services_ctx = []
    for svc in sorted(h.services, key=lambda x: (x.transport, x.port)):
        eps = by_service.get(svc.id, [])
        services_ctx.append(
            {
                "transport": svc.transport,
                "port": svc.port,
                "name": svc.name or "?",
                "product_version": " ".join(x for x in (svc.product, svc.version) if x) or None,
                "sources": _fmt_sources(src["service"].get(svc.id, []), scans),
                "first_seen": svc.first_seen,
                "stale": stale.get(f"{h.ip}:{svc.transport}/{svc.port}"),
                "endpoints": [_ep_ctx(e, stale) for e in eps],
                "conflicts": [describe(v) for v in corr.service_views(svc).values() if v.conflict]
                if svc.conflicts
                else [],
            }
        )
    return {
        "ip": h.ip,
        "hostnames": h.hostnames or [],
        "scope_status": h.scope_status,
        "merged_into": merged_into.get(h.ip),
        "aliases": aliases.get(h.ip, []),
        "services": services_ctx,
    }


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
