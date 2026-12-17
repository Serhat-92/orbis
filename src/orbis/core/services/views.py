"""Arayüz okuma modelleri (Faz 5, TUI ekranları).

TUI depolama katmanına erişemez (mimari test); bu servis ekranların ihtiyaç duyduğu veriyi
düz, değişmez veri sınıflarıyla döndürür. Mümkün olan her yerde ortak rapor modeli
(``ReportModel``) kullanılır: metinleri zaten temizlenmiş (T9) ve maskelenmiştir (T6).
Gösterim katmanı yine de her dış değeri ``plain()`` ile basar.

Tüm metotlar senkrondur ve okuma yapar; TUI bunları iş parçacığı worker'larında çağırır.
``scope_check`` dışında hiçbiri bir şey yazmaz.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.core.services.candidates import CandidateList, CandidateService
from orbis.core.services.diff import DiffService
from orbis.core.services.findings import FindingService
from orbis.core.services.inventory import InventoryService
from orbis.core.services.report import ReportService
from orbis.core.services.scope import ScopeService
from orbis.core.services.suggestions import SuggestionService
from orbis.core.services.workflow_runs import RunView, WorkflowRunStore
from orbis.core.services.workspace import WorkspaceService
from orbis.i18n import _
from orbis.intelligence.diff import DiffStatus, summary_text
from orbis.intelligence.findings import FALSE_POSITIVE, RESOLVED
from orbis.plugins.health import HealthReport
from orbis.reporting.model import (
    EvidenceFile,
    Finding,
    Host,
    ReportModel,
    Summary,
    clean,
)
from orbis.scope.evaluator import ScopeDecision
from orbis.scope.rules import ScopeRule
from orbis.storage.database import Database
from orbis.storage.tables import Endpoint, Report, Service
from orbis.storage.tables import Finding as FindingRow
from orbis.workflow.loader import load_workflow
from orbis.workflow.templates import template_names, templates_dir
from orbis.workspace.layout import WorkspaceLayout

CLOSED = (FALSE_POSITIVE, RESOLVED)


@dataclass(frozen=True)
class ScanRow:
    short_id: str
    tool: str
    tool_version: str | None
    profile: str
    targets: tuple[str, ...]
    risk: str
    state: str
    parse_status: str
    exit_code: int | None
    failure_reason: str | None
    origin: str
    created_at: datetime | None
    finished_at: datetime | None
    command: str | None  # maskelenmiş, yolları kısaltılmış (rapor modeli)
    workdir: str  # workspace köküne göreli
    evidence: tuple[EvidenceFile, ...] = ()


@dataclass(frozen=True)
class EndpointNode:
    url: str
    status_code: int | None
    title: str | None
    technologies: str | None
    stale: str | None
    diff: str | None
    findings: int


@dataclass(frozen=True)
class ServiceNode:
    key: str  # 192.0.2.10:tcp/22 (diff anahtarı)
    transport: str
    port: int
    name: str
    product_version: str | None
    sources: str
    first_seen: datetime | None
    stale: str | None
    diff: str | None
    conflicts: tuple[str, ...]
    findings: int
    endpoints: tuple[EndpointNode, ...]


@dataclass(frozen=True)
class HostNode:
    ip: str
    hostnames: tuple[str, ...]
    scope_status: str
    merged_into: str | None
    aliases: tuple[str, ...]
    diff: str | None
    services: tuple[ServiceNode, ...]

    @property
    def findings(self) -> int:
        return sum(s.findings + sum(e.findings for e in s.endpoints) for s in self.services)


@dataclass(frozen=True)
class AssetTree:
    hosts: tuple[HostNode, ...]
    candidates: tuple[str, ...]  # kapsam adayı adlar (ağaçta "?" ile)
    diff_label: str | None  # "0001 → 0004"
    total_hosts: int = 0  # sayfalama: gösterilenden fazlası varsa "daha fazla" satırı


@dataclass(frozen=True)
class _RunsDigest:
    label: str
    summary: str
    marks: dict[str, str]
    stale: dict[str, str]


_DIGESTS: dict[tuple[str, tuple[str, ...], tuple[str, ...], int], _RunsDigest] = {}


@dataclass(frozen=True)
class FindingsPage:
    items: list[Finding]
    total: int


@dataclass(frozen=True)
class TimelineEntry:
    at: datetime | None
    scan: str
    tool: str
    entity: str  # host / tcp/22 ssh / URL
    event: str  # seen | first_seen | NEW | CHANGED | REMOVED | UNVERIFIED


@dataclass(frozen=True)
class StatusChangeRow:
    at: datetime | None
    old: str
    new: str
    actor: str
    note: str


@dataclass(frozen=True)
class FindingDetail:
    finding: Finding
    history: tuple[StatusChangeRow, ...]


@dataclass(frozen=True)
class TemplateRow:
    name: str
    title: str
    description: str
    required_inputs: tuple[str, ...]


@dataclass(frozen=True)
class ReportRow:
    format: str
    path: str
    sha256: str
    created_at: datetime | None
    filters: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SuggestionRow:
    adapter: str
    profile: str
    target: str
    service: str | None
    reason: str


@dataclass(frozen=True)
class Overview:
    workspace: str
    mode: str
    summary: Summary
    recent: tuple[ScanRow, ...]
    running: tuple[ScanRow, ...]
    waiting_runs: tuple[str, ...]  # onay bekleyen workflow çalışmaları


@dataclass(frozen=True)
class SettingsView:
    workspaces: tuple[str, ...]
    active: str
    config: Mapping[str, str]
    language: str


class ViewService:
    def __init__(
        self,
        *,
        layout: Callable[[], WorkspaceLayout],
        db: Callable[[], Database],
        workspaces: WorkspaceService,
        reports: Callable[[], ReportService],
        inventory: Callable[[], InventoryService],
        diffs: Callable[[], DiffService],
        findings: Callable[[], FindingService],
        runs: Callable[[], WorkflowRunStore],
        scope: Callable[[], ScopeService],
        candidates: Callable[[], CandidateService],
        suggestions: Callable[[], SuggestionService],
        health: Callable[[], Coroutine[Any, Any, dict[str, HealthReport]]],
        config_items: Callable[[], Mapping[str, str]],
    ) -> None:
        self._layout = layout
        self._db = db
        self.workspaces = workspaces
        self._reports = reports
        self._inventory = inventory
        self._diffs = diffs
        self._findings = findings
        self._runs = runs
        self._scope = scope
        self._candidates = candidates
        self._suggestions = suggestions
        self._health = health
        self._config_items = config_items

    # ------------------------------------------------------------------ ortak
    def model(self) -> ReportModel:
        return self._reports().build_model()

    def scans(self, limit: int = 200) -> list[ScanRow]:
        # Yalnızca tarama ve kanıt bölümü (tüm rapor modeli kurulmaz; Faz 7 dal 6)
        items, files = self._reports().scans_section()
        commands = {s.short_id: s.command for s in items}
        evidence: dict[str, list[EvidenceFile]] = defaultdict(list)
        for ev in files:
            evidence[ev.scan].append(ev)
        out = []
        for sc in self._inventory().history(limit):
            out.append(
                ScanRow(
                    short_id=sc.short_id,
                    tool=sc.tool_id,
                    tool_version=sc.tool_version,
                    profile=sc.profile,
                    targets=tuple(str(t) for t in sc.targets or ()),
                    risk=sc.risk,
                    state=sc.state,
                    parse_status=sc.parse_status,
                    exit_code=sc.exit_code,
                    failure_reason=sc.failure_reason,
                    origin=sc.origin,
                    created_at=sc.created_at,
                    finished_at=sc.finished_at,
                    command=commands.get(sc.short_id),
                    workdir=f"scans/{sc.short_id}",
                    evidence=tuple(evidence.get(sc.short_id, ())),
                )
            )
        return out

    # ------------------------------------------------------------------ dashboard
    def overview(self) -> Overview:
        layout = self._layout()
        info = self.workspaces.info(layout)
        scans = self.scans(limit=50)
        waiting = tuple(
            r.short_id for r in self._runs().list() if r.status.value in ("PAUSED", "RUNNING")
        )
        return Overview(
            workspace=info.name,
            mode=info.mode,
            summary=self._reports().summary(changes=False),
            recent=tuple(scans[:8]),
            running=tuple(s for s in scans if s.state in ("RUNNING", "READY")),
            waiting_runs=waiting,
        )

    def changes_summary(self) -> str | None:
        """Panodaki değişiklik satırı; ayrı yüklenir (son iki çalışmanın farkı pahalıdır).
        Rapordaki özet satırıyla aynı metin (temizlenmiş)."""
        digest = self._last_runs_digest()
        return clean(digest.summary) if digest else None

    def suggestions(self) -> list[SuggestionRow]:
        """Öneri motoru kurulu araçları ister; ``health`` araç sürümlerini sorgular (hedefe
        dokunmaz)."""
        health = asyncio.run(self._health())
        available = {pid for pid, h in health.items() if h.usable}
        return [
            SuggestionRow(s.adapter, s.profile, s.target, s.service, s.reason)
            for s in self._suggestions().compute(available)
        ]

    # ------------------------------------------------------------------ varlıklar
    def asset_tree(self, limit: int | None = None) -> AssetTree:
        """Varlık ağacı; ``limit``: ilk bu kadar host (TUI sayfası, aynı sıra)."""
        marks, label, stale = self._diff_marks_and_stale()
        svc_counts, ep_counts = self._finding_counts()
        hosts = tuple(
            self._host_node(h, marks, svc_counts, ep_counts)
            for h in self._reports().hosts_section(limit, 0, stale)
        )
        candidates = tuple(c.value for c in self._candidates().list().items)
        total = self._reports().summary(changes=False).hosts
        return AssetTree(hosts, candidates, label, total)

    def _host_node(
        self,
        h: Host,
        marks: Mapping[str, str],
        svc_counts: Mapping[str, int],
        ep_counts: Mapping[str, int],
    ) -> HostNode:
        services = []
        for s in h.services:
            key = f"{h.ip}:{s.transport}/{s.port}"
            services.append(
                ServiceNode(
                    key=key,
                    transport=s.transport,
                    port=s.port,
                    name=s.name,
                    product_version=s.product_version,
                    sources=s.sources,
                    first_seen=s.first_seen,
                    stale=s.stale,
                    diff=marks.get(key),
                    conflicts=tuple(s.conflicts),
                    findings=svc_counts.get(key, 0),
                    endpoints=tuple(
                        EndpointNode(
                            e.url,
                            e.status_code,
                            e.title,
                            e.technologies,
                            e.stale,
                            marks.get(e.url),
                            ep_counts.get(e.url, 0),
                        )
                        for e in s.endpoints
                    ),
                )
            )
        return HostNode(
            ip=h.ip,
            hostnames=tuple(h.hostnames),
            scope_status=h.scope_status,
            merged_into=h.merged_into,
            aliases=tuple(h.aliases),
            diff=marks.get(h.ip),
            services=tuple(services),
        )

    def _diff_marks(self) -> tuple[dict[str, str], str | None]:
        marks, label, _stale = self._diff_marks_and_stale()
        return marks, label

    def _diff_marks_and_stale(self) -> tuple[dict[str, str], str | None, dict[str, str]]:
        """Son çalışmaya göre NEW / CHANGED / REMOVED / UNVERIFIED (UNCHANGED işaretlenmez) ve
        raporun bayat işaretleri (REMOVED / UNVERIFIED)."""
        digest = self._last_runs_digest()
        if digest is None:
            return {}, None, {}
        return digest.marks, digest.label, digest.stale

    def _last_runs_digest(self) -> _RunsDigest | None:
        """Son iki çalışmanın farkının TUI'nin kullandığı küçük özeti; süreç içinde önbellek
        (Faz 7 dal 6): pano, varlık ağacı aynı farkı yeniden hesaplamaz. Tüm fark sonucu değil
        yalnızca değişen kayıtlar tutulur. Anahtar: workspace, taramalar ve uygulanmış replay
        sayısı (tamamlanmış taramanın etkin gözlemleri yalnızca replay apply ile değişir)."""
        diffs = self._diffs()
        try:
            old, new = diffs.last_runs()
        except InputError:
            return None
        key = (str(self._db().path), tuple(old), tuple(new), diffs.applied_replays())
        hit = _DIGESTS.get(key)
        if hit is not None:
            return hit
        result = diffs.compare(old, new)
        hit = _RunsDigest(
            label=f"{result.old_label} → {result.new_label}",
            summary=summary_text(result, include_unchanged=False),
            marks={
                e.key: ("NEW" if e.status is DiffStatus.NEW_FIRST_COVERAGE else e.status.value)
                for e in result.entries
                if e.status is not DiffStatus.UNCHANGED
            },
            stale={
                e.key: e.status.value
                for e in result.entries
                if e.status in (DiffStatus.REMOVED, DiffStatus.UNVERIFIED)
            },
        )
        if len(_DIGESTS) >= 4:
            _DIGESTS.pop(next(iter(_DIGESTS)))
        _DIGESTS[key] = hit
        return hit

    def _finding_counts(self) -> tuple[dict[str, int], dict[str, int]]:
        """Açık bulgu sayıları: servis anahtarı → n (servis düzeyi), URL → n (endpoint)."""
        svc: dict[str, int] = {}
        ep: dict[str, int] = {}
        with self._db().session() as s:
            open_ = FindingRow.status.not_in(CLOSED)
            q = (
                select(Service, func.count(FindingRow.id))
                .join(FindingRow, FindingRow.service_id == Service.id)
                .where(open_, FindingRow.endpoint_id.is_(None))
                .group_by(Service.id)
            )
            for service, n in s.execute(q):
                svc[f"{service.host.ip}:{service.transport}/{service.port}"] = n
            q2 = (
                select(Endpoint.url, func.count(FindingRow.id))
                .join(FindingRow, FindingRow.endpoint_id == Endpoint.id)
                .where(open_)
                .group_by(Endpoint.url)
            )
            for url, n in s.execute(q2):
                ep[url] = n
        return svc, ep

    def timeline(self, ip: str) -> list[TimelineEntry]:
        """Varlık zaman çizelgesi (Faz 3'ten devralınan): hangi tarama ne zaman neyi gördü,
        son çalışmanın diff sonucu. En yeni önce."""
        view = self._inventory().show(ip)
        times = {
            sc.short_id: (sc.created_at, sc.tool_id) for sc in self._inventory().history(10_000)
        }
        out: list[TimelineEntry] = []
        seen_first: set[str] = set()

        def add(entity: str, refs: Sequence[Any]) -> None:
            for scan_id in sorted({r.scan_short_id for r in refs}):
                at, tool = times.get(scan_id, (None, "?"))
                event = "seen" if entity in seen_first else "first_seen"
                seen_first.add(entity)
                out.append(TimelineEntry(at, scan_id, tool, entity, event))

        add(view.host.ip, view.host_sources)
        for svc in view.services:
            label = f"{svc.transport}/{svc.port} {svc.name or '?'}"
            add(label, view.service_sources.get(svc.id, ()))
        marks, _label = self._diff_marks()
        latest = max(times, default=None)
        for svc in view.services:
            mark = marks.get(f"{view.host.ip}:{svc.transport}/{svc.port}")
            if mark and latest:
                at, tool = times[latest]
                label = f"{svc.transport}/{svc.port} {svc.name or '?'}"
                out.append(TimelineEntry(at, latest, tool, label, mark))
        return sorted(out, key=lambda e: (e.at is None, e.at, e.scan), reverse=True)

    # ------------------------------------------------------------------ bulgular
    def findings(self) -> list[Finding]:
        return self._reports().findings_section()

    def findings_page(self, limit: int) -> FindingsPage:
        """İlk ``limit`` bulgu (TUI sayfası; tam listeyle aynı sıra) ve toplam."""
        items = self._reports().findings_section(limit)
        return FindingsPage(items, self._reports().finding_count())

    def finding(self, finding_id: str) -> FindingDetail:
        found = next(iter(self._reports().findings_section(finding_id=finding_id)), None)
        if found is None:
            raise InputError(_("Bulgu bulunamadı: {sid}").format(sid=finding_id), code="E1010")
        view = self._findings().show(finding_id)
        history = tuple(
            StatusChangeRow(c.created_at, c.old_status, c.new_status, c.actor, c.note or "")
            for c in view.changes
        )
        return FindingDetail(found, history)

    # ------------------------------------------------------------------ workflow / rapor
    def runs(self) -> list[RunView]:
        return list(reversed(self._runs().list()))

    def templates(self) -> list[TemplateRow]:
        out = []
        for name in template_names():
            wf = load_workflow(templates_dir() / f"{name}.yaml")
            required = tuple(n for n, i in wf.inputs.items() if i.required)
            out.append(TemplateRow(name, wf.name, " ".join(wf.description.split()), required))
        return out

    def reports(self) -> list[ReportRow]:
        with self._db().session() as s:
            rows = s.scalars(select(Report).order_by(Report.created_at.desc())).all()
            return [
                ReportRow(r.format, r.path, r.sha256, r.created_at, r.filters or {}) for r in rows
            ]

    # ------------------------------------------------------------------ kapsam
    def scope_rules(self) -> list[ScopeRule]:
        return list(self._scope().load().rules)

    def candidates(self) -> CandidateList:
        return self._candidates().list()

    def scope_check(self, target: str, test_type: TestType) -> ScopeDecision:
        """``orbis scope check`` ile aynı: karar audit log'a yazılır, hiçbir şey çalışmaz."""
        return self._scope().check(target, test_type)

    # ------------------------------------------------------------------ ayarlar
    def settings(self) -> SettingsView:
        from orbis.i18n import language  # noqa: PLC0415

        return SettingsView(
            workspaces=tuple(self.workspaces.list()),
            active=self._layout().name,
            config=dict(self._config_items()),
            language=language(),
        )

    def health(self) -> dict[str, HealthReport]:
        return asyncio.run(self._health())


__all__ = [
    "AssetTree",
    "EndpointNode",
    "FindingDetail",
    "HostNode",
    "Overview",
    "ReportRow",
    "ScanRow",
    "ServiceNode",
    "SettingsView",
    "StatusChangeRow",
    "SuggestionRow",
    "TemplateRow",
    "TimelineEntry",
    "ViewService",
]
