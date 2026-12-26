"""ScanService: adaptör seçimi → komut → önizleme → onay → yürütme → ayrıştırma
→ envantere aktarma (spec 6.4)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import shutil
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.adapters.base import (
    Adapter,
    CommandSpec,
    CoverageClaim,
    OutputFile,
    ParamExplanation,
    ScanRequest,
)
from orbis.core.config import Config
from orbis.core.events import (
    APPROVAL_REQUESTED,
    ASSET_CREATED,
    ASSET_UPDATED,
    OBSERVATION_CREATED,
    PARSE_COMPLETED,
    PARSE_FAILED,
    SCAN_OUTPUT_LINE,
    SCAN_PROGRESS,
    SCAN_STATE_CHANGED,
    SCOPE_CANDIDATE_FOUND,
    EventBus,
)
from orbis.core.exceptions import (
    AdapterNotFoundError,
    ExecutionError,
    PrivilegeError,
    ScopeViolationError,
    ToolNotFoundError,
)
from orbis.core.models.enums import ParseStatus, Risk, ScanState
from orbis.core.models.observation import OBS_DNS, Observation
from orbis.core.plugin_guard import (
    PluginOutputError,
    SpecContext,
    check_observations,
    validate_spec,
)
from orbis.core.progress import parse_progress
from orbis.core.services.scope import ScopeService
from orbis.execution.lifecycle import Lifecycle
from orbis.execution.process import is_root, minimal_env
from orbis.execution.runner import ExecResult, ExecutionEngine, sha256_file
from orbis.execution.validation import validate_wordlist
from orbis.i18n import _
from orbis.intelligence.coverage import coverage_result, nmap_claims, worst
from orbis.normalize.pinning import unpin_observation, unpin_url
from orbis.parsers.base import ParseContext, ParseResult, get_parser
from orbis.plugins.manifest import Manifest
from orbis.scope.evaluator import ScopeDecision
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.repositories.scans import ScanRepository
from orbis.storage.tables import (
    Coverage,
    Endpoint,
    EntityObservation,
    Evidence,
    ObservationRow,
    Scan,
    Technology,
)
from orbis.workspace.layout import WorkspaceLayout


@dataclass
class PreparedScan:
    """Önizleme: kullanıcıya gösterilen ve aynen çalıştırılacak olan komut."""

    tool_id: str
    profile: str
    short_id: str | None  # dry-run'da None
    spec: CommandSpec
    explanations: list[ParamExplanation]
    decisions: list[ScopeDecision]
    coverage: list[CoverageClaim]
    tool_version: str | None = None
    warnings: list[str] = field(default_factory=list)
    rejection: str | None = None
    elevated: bool = False  # yalnızca bu araç süreci sudo ile yükseltilir
    # IP sabitleme: hostname → kapsam kontrolünde doğrulanan adresler (spec 10.4)
    pins: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Sabitlenemeyen hedefler: başlamadan hemen önce kapsam ve DNS yeniden kontrol edilir
    # (hedef → kontroldeki adresler; R13)
    recheck: dict[str, tuple[str, ...]] = field(default_factory=dict)
    lifecycle: Lifecycle = field(default_factory=Lifecycle)

    @property
    def allowed(self) -> bool:
        return self.rejection is None

    @property
    def needs_strong_confirmation(self) -> bool:
        """MÜDAHALECİ işlemler toplu onayla (--yes) atlanamaz."""
        return self.spec.risk is Risk.INTRUSIVE


@dataclass
class ScanOutcome:
    short_id: str
    state: ScanState
    parse_status: ParseStatus
    exec_result: ExecResult | None
    parse_result: ParseResult | None
    inventory_stats: dict[str, int]
    workdir: Path


def _scope_bound(
    explanations: Sequence[ParamExplanation], decisions: Sequence[ScopeDecision]
) -> list[ParamExplanation]:
    """Hedef belirtecinin açıklaması kapsam kararını söyler (B-06).

    Adaptör ``explain``'i karardan habersiz yazar; reddedilen hedef için "kapsam kontrolünden
    geçti" demesin diye metni çekirdek, bu önizlemenin kararına göre bağlar."""
    verdict = {d.target: d for d in decisions}
    out: list[ParamExplanation] = []
    for e in explanations:
        d = verdict.get(e.token)
        if d is None:
            out.append(e)
        elif d.allowed:
            out.append(dataclasses.replace(e, summary=_("Hedef (kapsam kontrolünden geçti)")))
        else:
            summary = _("Hedef (kapsam dışı: {reason}; çalıştırılmaz)").format(reason=d.reason)
            out.append(dataclasses.replace(e, summary=summary))
    return out


class ScanService:
    def __init__(
        self,
        layout: WorkspaceLayout,
        db: Database,
        scope: ScopeService,
        audit: AuditLog,
        adapters: Mapping[str, Adapter],
        engine: ExecutionEngine | None = None,
        bus: EventBus | None = None,
        root_check: Callable[[], bool] = is_root,
        config: Config | None = None,
    ) -> None:
        self.layout = layout
        self.db = db
        self.scope = scope
        self.audit = audit
        self.adapters = adapters
        self.engine = engine or ExecutionEngine()
        self.bus = bus or EventBus()
        self.root_check = root_check
        self.config = config or Config()

    def adapter(self, tool_id: str) -> Adapter:
        try:
            return self.adapters[tool_id]
        except KeyError:
            raise AdapterNotFoundError(
                _("Adaptör bulunamadı: {tool_id}").format(tool_id=tool_id),
                fix=f"Mevcut: {', '.join(self.adapters)}",
            ) from None

    # ------------------------------------------------------------ önizleme
    async def prepare(
        self,
        tool_id: str,
        request: ScanRequest,
        *,
        dry_run: bool = False,
        elevate: bool = False,
    ) -> PreparedScan:
        adapter = self.adapter(tool_id)
        request = self._resolve_wordlist(adapter, request)
        request = self._resolve_dns_resolver(adapter, request)
        if dry_run:
            short_id = None
            with self.db.session() as s:
                preview_id = ScanRepository(s).next_short_id()
            workdir = self.layout.scans_dir / preview_id
        else:
            short_id = self.db.write(lambda s: self._reserve(s, tool_id, request))
            workdir = self.layout.scan_dir(short_id)

        lifecycle = Lifecycle(on_change=self._state_cb(short_id))
        lifecycle.to(ScanState.VALIDATING)
        try:
            spec = self._built(tool_id, adapter, request, workdir)
        except Exception as exc:
            lifecycle.to(ScanState.REJECTED)
            if short_id:
                self._finish_rejected(short_id, f"validation: {exc}")
            raise
        try:
            return await self._prepare_rest(
                tool_id, adapter, request, workdir, spec, short_id, lifecycle, elevate, dry_run
            )
        except PluginOutputError as exc:
            lifecycle.to(ScanState.REJECTED)
            if short_id:
                self._finish_rejected(short_id, f"validation: {exc}")
            raise

    def _built(
        self,
        tool_id: str,
        adapter: Adapter,
        request: ScanRequest,
        workdir: Path,
        resolved: tuple[str, ...] = (),
    ) -> CommandSpec:
        """``adapter.build`` + çekirdek doğrulaması (ADR-013): plugin çıktısı güvenilmezdir."""
        spec = adapter.build(request, workdir)
        manifest = getattr(adapter, "manifest", None)
        core_values: tuple[str, ...] = ()
        from orbis.plugins.manager import BUILTIN  # noqa: PLC0415 — döngüsel içe aktarma

        if type(adapter) in BUILTIN:  # yalnızca platform adaptörleri; alt sınıflar değil
            extras = getattr(adapter, "core_values", None)
            core_values = tuple(extras(request)) if callable(extras) else ()
        ctx = SpecContext.build(
            request,
            workdir,
            manifest if isinstance(manifest, Manifest) else None,
            self.config.get(f"tools.{tool_id}.executable"),
            resolved,
            getattr(adapter, "target_flag", None),
            core_values,
            builtin=type(adapter) in BUILTIN,
        )
        validate_spec(spec, ctx)
        return spec

    async def _prepare_rest(
        self,
        tool_id: str,
        adapter: Adapter,
        request: ScanRequest,
        workdir: Path,
        spec: CommandSpec,
        short_id: str | None,
        lifecycle: Lifecycle,
        elevate: bool,
        dry_run: bool,
    ) -> PreparedScan:

        manifest = getattr(adapter, "manifest", None)
        contacts = getattr(manifest, "contacts_target", True)
        decisions = [
            self.scope.check(
                t, spec.test_type, ports=spec.ports, scan=short_id, contacts_target=contacts
            )
            for t in spec.targets
        ]
        pins: dict[str, tuple[str, ...]] = {}
        recheck: tuple[str, ...] = ()
        warnings_pre: list[str] = []
        pin_plan = getattr(adapter, "pin_request", None)
        if getattr(manifest, "pin_resolved_ips", False) and all(d.allowed for d in decisions):
            if callable(pin_plan):
                # Web araçları (R13): URL'deki ad doğrulanan IP'ye, ad Host başlığına
                plan = pin_plan(dataclasses.replace(request, targets=spec.targets), decisions)
                if plan is not None and plan.request is not None:
                    for d in decisions:
                        host = urlsplit(d.target).hostname
                        if host and d.resolved_addresses:
                            pins[host] = d.resolved_addresses
                    request = plan.request
                    spec = dataclasses.replace(
                        self._built(tool_id, adapter, request, workdir), url_pins=plan.url_pins
                    )
                    decisions = [
                        self.scope.check(
                            t,
                            spec.test_type,
                            ports=spec.ports,
                            scan=short_id,
                            contacts_target=contacts,
                        )
                        for t in spec.targets
                    ]
                elif plan is not None:
                    recheck = plan.recheck
                    warnings_pre.append(
                        _(
                            "IP sabitlenemedi ({reason}); başlamadan hemen önce kapsam ve DNS "
                            "yanıtı yeniden kontrol edilecek."
                        ).format(reason=plan.reason)
                    )
            else:
                pinned: list[str] = []
                for target, decision in zip(spec.targets, decisions, strict=True):
                    if decision.resolved_addresses:
                        pins[target] = decision.resolved_addresses
                        pinned += [a for a in decision.resolved_addresses if a not in pinned]
                    elif target not in pinned:
                        pinned.append(target)
                if pins:
                    request = dataclasses.replace(request, targets=tuple(pinned))
                    spec = self._built(tool_id, adapter, request, workdir)
                    decisions = [
                        self.scope.check(
                            t,
                            spec.test_type,
                            ports=spec.ports,
                            scan=short_id,
                            contacts_target=contacts,
                        )
                        for t in spec.targets
                    ]
        explanations = _scope_bound(adapter.explain(spec), decisions)
        privilege_problem: str | None = None
        elevated = False
        if spec.requires_root and not self.root_check():
            if elevate:
                wrapped = self._elevate(spec)
                if wrapped is None:
                    privilege_problem = f"{spec.argv[0]} veya sudo bulunamadı."
                else:
                    spec, elevated = wrapped, True
                    explanations = [
                        ParamExplanation(
                            f"sudo -n -- {spec.argv[3]}",
                            _(
                                "Yalnızca bu araç süreci root yetkisiyle çalışır (önbellekteki "
                                "sudo kimliği; parola sorulmaz)"
                            ),
                            None,
                        ),
                        *explanations,
                    ]
            else:
                privilege_problem = (
                    "Seçilen parametreler ham soket (root) gerektiriyor; platform root olarak "
                    "çalışmaz. Tek seferlik yükseltme için --sudo kullanın veya araca "
                    "cap_net_raw yeteneği tanımlayın."
                )
        prepared = PreparedScan(
            tool_id=tool_id,
            profile=request.profile,
            short_id=short_id,
            spec=spec,
            elevated=elevated,
            explanations=explanations,
            decisions=decisions,
            coverage=adapter.coverage(spec),
            lifecycle=lifecycle,
        )
        prepared.pins = pins
        by_target = {d.target: d.resolved_addresses for d in decisions}
        prepared.recheck = {t: by_target.get(t, ()) for t in recheck}
        prepared.warnings.extend(warnings_pre)
        for name, addrs in pins.items():
            prepared.warnings.append(
                _("IP sabitleme: {name} → {addrs} (doğrulanan adres taranır)").format(
                    name=name, addrs=", ".join(addrs)
                )
            )
        for d in decisions:
            prepared.warnings.extend(d.warnings)
        if elevate and not spec.requires_root:
            prepared.warnings.append(_("--sudo yok sayıldı: komut root gerektirmiyor."))
        if elevated:
            prepared.warnings.append(
                _("Bu komut sudo ile root yetkisinde çalışacak; toplu onay (--yes) kullanılamaz.")
            )
        if spec.raw_args:
            prepared.warnings.append(
                _("Ham argümanlar (--raw-args) kullanılıyor: {args}").format(
                    args=" ".join(spec.raw_args)
                )
            )

        prepared.tool_version = await self._tool_version(tool_id, prepared)
        if short_id:
            self._update(short_id, risk=spec.risk.value)

        denied = [d for d in decisions if not d.allowed]
        if denied:
            prepared.rejection = "; ".join(f"{d.target}: {d.reason}" for d in denied)
        elif privilege_problem:
            prepared.rejection = privilege_problem

        self.audit.write(
            "preview",
            scan=short_id,
            dry_run=dry_run,
            tool=tool_id,
            argv=list(spec.argv),
            risk=spec.risk.value,
            allowed=prepared.allowed,
            elevated=elevated,
        )
        if prepared.rejection:
            lifecycle.to(ScanState.REJECTED)
            if short_id:
                self._finish_rejected(short_id, prepared.rejection)
        else:
            lifecycle.to(ScanState.AWAITING_APPROVAL)
            if short_id:
                self._update(
                    short_id, state=ScanState.AWAITING_APPROVAL.value, argv=list(spec.argv)
                )
                self.bus.emit(
                    APPROVAL_REQUESTED,
                    workspace=self.layout.name,
                    correlation_id=short_id,
                    data={
                        "source": "scan",
                        "scan": short_id,
                        "tool": tool_id,
                        "risk": spec.risk.value,
                        "strong": spec.risk is Risk.INTRUSIVE or elevated,
                    },
                )
        return prepared

    def decline(self, prepared: PreparedScan) -> None:
        prepared.lifecycle.to(ScanState.DECLINED)
        self.audit.write("approval", scan=prepared.short_id, decision="declined")
        if prepared.short_id:
            self._update(prepared.short_id, state=ScanState.DECLINED.value)

    # ------------------------------------------------------------ yürütme
    async def execute(
        self,
        prepared: PreparedScan,
        *,
        approved_via: str = "interactive",
        on_spawn: Callable[[int], None] | None = None,
    ) -> ScanOutcome:
        if prepared.short_id is None:
            raise ExecutionError(_("Dry-run önizlemesi çalıştırılamaz."))
        if not prepared.allowed:
            raise ScopeViolationError(
                _("Tarama reddedildi: {rejection}").format(rejection=prepared.rejection),
                fix=_("orbis scope check <hedef> ile kararın nedenini inceleyin."),
            )
        if prepared.needs_strong_confirmation and approved_via != "interactive-strong":
            raise ExecutionError(
                _("MÜDAHALECİ işlemler toplu onayla (--yes) çalıştırılamaz."),
                fix=_("Komutu --yes olmadan çalıştırıp onay metnini yazın."),
            )
        if prepared.spec.requires_root and not self.root_check() and not prepared.elevated:
            raise PrivilegeError(_("Root gerektiren parametreler; platform root olarak çalışmaz."))
        if prepared.elevated:
            if not approved_via.startswith("interactive"):
                raise PrivilegeError(
                    _("sudo ile yükseltilen işlemler toplu onayla (--yes) çalıştırılamaz."),
                    why=_("Ayrıcalık yükseltme açık kullanıcı onayı gerektirir (T11)."),
                )
            await self.check_sudo()

        short_id = prepared.short_id
        spec = prepared.spec
        workdir = self.layout.scan_dir(short_id)
        lifecycle = prepared.lifecycle
        self._recheck(prepared)
        lifecycle.to(ScanState.READY)
        self.audit.write(
            "approval", scan=short_id, decision="approved", via=approved_via, argv=list(spec.argv)
        )
        lifecycle.to(ScanState.RUNNING)
        self._update(short_id, state=ScanState.RUNNING.value)

        def on_line(stream: str, line: str) -> None:
            self.bus.emit(
                SCAN_OUTPUT_LINE,
                workspace=self.layout.name,
                correlation_id=short_id,
                data={"stream": stream, "line": line},
            )
            progress = parse_progress(line)
            if progress is not None:
                self.bus.emit(
                    SCAN_PROGRESS,
                    workspace=self.layout.name,
                    correlation_id=short_id,
                    data=progress,
                )

        try:
            if on_spawn is None:
                result = await self.engine.run(spec, prepared.decisions, workdir, on_line=on_line)
            else:
                result = await self.engine.run(
                    spec, prepared.decisions, workdir, on_line=on_line, on_spawn=on_spawn
                )
        except asyncio.CancelledError:
            lifecycle.to(ScanState.CANCELLED)
            self._update(short_id, state=ScanState.CANCELLED.value, failure_reason="cancelled")
            self.audit.write("scan.cancelled", scan=short_id)
            self._write_command_json(workdir, prepared, None)
            raise
        except (ToolNotFoundError, ScopeViolationError) as exc:
            lifecycle.to(ScanState.FAILED)
            self._update(short_id, state=ScanState.FAILED.value, failure_reason=str(exc))
            raise

        lifecycle.to(result.state)
        self._write_command_json(workdir, prepared, result)
        checksums = self._checksums(workdir)

        parse_result: ParseResult | None = None
        parse_status = ParseStatus.SKIPPED
        stats: dict[str, int] = {}
        if result.state is ScanState.COMPLETED or (
            result.state in (ScanState.TIMEOUT, ScanState.CANCELLED)
        ):
            parse_result, parse_status, stats = self._parse_and_store(
                prepared, workdir, checksums, result.state
            )

        self._update(
            short_id,
            state=result.state.value,
            parse_status=parse_status.value,
            exit_code=result.exit_code,
            failure_reason=result.failure_reason,
            started_at=result.started_at,
            finished_at=result.finished_at,
        )
        self.audit.write(
            "scan.finished",
            scan=short_id,
            state=result.state.value,
            parse_status=parse_status.value,
            exit_code=result.exit_code,
        )
        return ScanOutcome(
            short_id, result.state, parse_status, result, parse_result, stats, workdir
        )

    async def check_sudo(self) -> None:
        """sudo kimliği önbellekte mi? Platform parola istemez ve parola görmez."""
        try:
            rc, _out = await self.engine.probe(["sudo", "-n", "true"], timeout_s=5)
        except ToolNotFoundError as exc:
            raise PrivilegeError(_("sudo bulunamadı.")) from exc
        if rc != 0:
            raise PrivilegeError(
                _("sudo kimliği önbellekte değil."),
                fix=_("Önce terminalde `sudo -v` çalıştırın, sonra komutu tekrarlayın."),
            )

    def _recheck(self, prepared: PreparedScan) -> None:
        """Sabitlenemeyen hedefler (R13): onaydan sonra, süreç başlamadan hemen önce kapsamı
        yeniden değerlendirir. Ad artık kapsam dışına çözümleniyorsa veya DNS yanıtı önizlemedeki
        kontrolden farklıysa tarama başlamaz (DNS rebinding penceresi daraltılır)."""
        if not prepared.recheck:
            return
        manifest = getattr(self.adapter(prepared.tool_id), "manifest", None)
        contacts = getattr(manifest, "contacts_target", True)
        for target, before in prepared.recheck.items():
            d = self.scope.check(
                target,
                prepared.spec.test_type,
                ports=prepared.spec.ports,
                scan=prepared.short_id,
                contacts_target=contacts,
            )
            changed = set(d.resolved_addresses) != set(before)
            if d.allowed and not changed:
                continue
            reason = (
                d.reason
                if not d.allowed
                else (
                    f"DNS yanıtı değişti: {', '.join(before) or '—'} → "
                    f"{', '.join(d.resolved_addresses) or '—'}"
                )
            )
            assert prepared.short_id is not None  # noqa: S101
            prepared.lifecycle.to(ScanState.REJECTED)
            self._finish_rejected(prepared.short_id, f"recheck: {reason}")
            raise ScopeViolationError(
                _("Tarama başlatılmadı: {target} ({reason})").format(target=target, reason=reason),
                why=_("Kapsam kontrolü ile süreç başlangıcı arasında DNS yanıtı değişti (R13)."),
            )

    # ------------------------------------------------------------- içe aktarma
    def import_file(self, tool_id: str, source: Path) -> ScanOutcome:
        """Platform dışında üretilmiş bir ham çıktıyı içe aktarır (spec 5.12).

        Tarama ``origin=import`` olarak işaretlenir; komut satırı bilinmediği için
        coverage yalnızca çıktıdan çıkarılabildiği kadar doldurulur.
        """
        adapter = self.adapter(tool_id)
        manifest = getattr(adapter, "manifest", None)
        if manifest is None:
            raise ExecutionError(
                _("{tool_id} içe aktarmayı desteklemiyor.").format(tool_id=tool_id)
            )
        primary = manifest.output["primary"]
        try:
            src = source.expanduser().resolve(strict=True)
        except OSError as exc:
            raise ExecutionError(
                _("Dosya bulunamadı: {source}").format(source=source), code="E1011"
            ) from exc
        if not src.is_file() or src.stat().st_size > 512 * 1024 * 1024:
            raise ExecutionError(
                _("İçe aktarılacak dosya geçersiz: {src}").format(src=src), code="E1011"
            )

        suffix = {"xml": "raw.xml", "json": "raw.json", "jsonl": "raw.jsonl"}.get(
            primary.format or "", "raw.txt"
        )
        request = ScanRequest(targets=(), profile="import")
        short_id = self.db.write(lambda s: self._reserve(s, tool_id, request))
        workdir = self.layout.scan_dir(short_id)
        raw = workdir / suffix
        raw.write_bytes(src.read_bytes())
        raw.chmod(0o400)  # ham kanıt değiştirilmez

        parser = get_parser(primary.parser)
        pr = _guarded(parser.parse(raw, ParseContext(short_id, None, ())))
        # Komut satırı bilinmediği için yalnızca çıktıdan çıkarılabilen coverage (spec 5.12).
        claims = nmap_claims((), (), pr.observations) if tool_id == "nmap" else []
        targets = sorted({c.target for c in claims})
        spec = CommandSpec(
            tool_id=tool_id,
            argv=(manifest.tool.executable, "<içe aktarıldı>"),
            targets=tuple(targets),
            test_type=manifest.scope_test_type,
            outputs=(OutputFile("primary", Path(suffix), primary.parser),),
            timeout_s=1,
            risk=manifest.risk,
            requires_root=False,
        )
        prepared = PreparedScan(
            tool_id=tool_id,
            profile="import",
            short_id=short_id,
            spec=spec,
            explanations=[],
            decisions=[],
            coverage=claims,
            tool_version=pr.tool_version,
        )
        self._write_command_json(workdir, prepared, None, imported_from=str(src))
        checksums = self._checksums(workdir)
        _scan_id, status, stats = self._store(
            prepared, workdir, checksums, pr, raw, ScanState.COMPLETED
        )
        self._update(
            short_id,
            state=ScanState.COMPLETED.value,
            parse_status=status.value,
            origin="import",
            tool_version=pr.tool_version,
            targets=targets,
            argv=list(spec.argv),
            risk=manifest.risk.value,
        )
        self.audit.write(
            "import", scan=short_id, tool=tool_id, source=str(src), parse_status=status.value
        )
        return ScanOutcome(short_id, ScanState.COMPLETED, status, None, pr, stats, workdir)

    def refresh_findings(self, observations: Sequence[str] | None = None) -> dict[str, int]:
        """Bulgu kurallarını gözlemlere uygular (idempotent; spec 8.5).

        ``observations`` verilmezse tüm etkin gözlemler (tam yeniden değerlendirme); verilirse
        yalnızca o yeni gözlemler (artımlı; bir taramadan sonra)."""
        from orbis.storage.repositories.findings import FindingRepository  # noqa: PLC0415

        if observations is None:
            return self.db.write(lambda s: FindingRepository(s).refresh())

        def fn(s: Session) -> dict[str, int]:
            rows = [
                r
                for chunk in chunks(observations)
                for r in s.scalars(select(ObservationRow).where(ObservationRow.id.in_(chunk)))
            ]
            rows.sort(key=lambda r: (_utc(r.observed_at), _utc(r.created_at)))
            return FindingRepository(s).derive_from(rows, fresh=True)

        return self.db.write(fn)

    def refresh_correlation(
        self,
        observations: Sequence[str] | None = None,
        services: Collection[str] = (),
    ) -> dict[str, int]:
        """Çelişki işaretleri ve kaynak güvenilirliğine göre gösterilen değerler (spec 8.4).

        ``observations`` verilmezse tüm servis ve teknolojiler; verilirse yalnızca bu gözlemlerin
        dokunduğu servisler (gözlemin kendisi, uç noktasının ya da teknolojisinin servisi),
        teknolojiler ve ``services`` (ör. uç noktası başka servise geçen eski servis)."""
        from orbis.storage.repositories.correlation import CorrelationRepository  # noqa: PLC0415

        if observations is None:
            return self.db.write(lambda s: CorrelationRepository(s).refresh())

        def fn(s: Session) -> dict[str, int]:
            touched: dict[str, set[str]] = {"service": set(services), "technology": set()}
            endpoints: set[str] = set()
            for chunk in chunks(observations):
                for etype, eid in s.execute(
                    select(EntityObservation.entity_type, EntityObservation.entity_id).where(
                        EntityObservation.observation_id.in_(chunk)
                    )
                ):
                    if etype == "endpoint":
                        endpoints.add(eid)
                    elif etype in touched:
                        touched[etype].add(eid)
            for chunk in chunks(sorted(touched["technology"])):
                endpoints.update(
                    s.scalars(select(Technology.endpoint_id).where(Technology.id.in_(chunk)))
                )
            for chunk in chunks(sorted(endpoints)):
                touched["service"].update(
                    sid
                    for sid in s.scalars(select(Endpoint.service_id).where(Endpoint.id.in_(chunk)))
                    if sid
                )
            return CorrelationRepository(s).refresh(touched["service"], touched["technology"])

        return self.db.write(fn)

    def rebuild(self) -> dict[str, int]:
        """Türetilmiş her şeyi tüm etkin gözlemlerden yeniden hesaplar (``orbis workspace
        rebuild``): envanter, kapsam durumları, çelişkiler ve bulgular.

        Taramalardan sonra türetme artımlıdır; bu komut tam yeniden değerlendirmedir (sonuç
        artımlı türetmeyle aynı olmalıdır; bkz. tests/property/test_incremental.py). Kullanıcı
        kararları (bulgu durumları, birleştirmeler, çözümler, öneri kararları) korunur."""
        from orbis.storage.repositories.findings import batches  # noqa: PLC0415
        from orbis.storage.repositories.inventory import InventoryRepository  # noqa: PLC0415

        def derive(s: Session) -> dict[str, int]:
            ids = s.scalars(
                select(ObservationRow.id)
                .where(ObservationRow.replay_id.is_(None))
                .order_by(ObservationRow.observed_at, ObservationRow.created_at)
            ).all()
            repo = InventoryRepository(s)  # önbellekler parçalar arasında korunur
            stats: dict[str, int] = {}
            for rows in batches(s, ids, 20_000):
                for k, v in repo.derive_from(rows).items():
                    stats[k] = stats.get(k, 0) + v
            return stats

        stats = dict(self.db.write(derive))
        stats.update({f"scope_{k}": v for k, v in self.recompute_scope().items()})
        stats.update(self.refresh_correlation())
        stats.update(self.refresh_findings())
        self.audit.write("workspace.rebuilt", **stats)
        return stats

    def recompute_scope(self) -> dict[str, int]:
        """Envanterin kapsam durumlarını kurallardan yeniden hesaplar (spec 10.5).

        Keşfedilen ama kapsam kurallarınca tanımlı olmayan her ad/IP ``candidate`` olur;
        adaylar öneri motorunun ve taramaların girdisi olamaz.
        """
        evaluator = self.scope.evaluator()
        found: list[tuple[str, str]] = []
        counts = self.db.write(
            lambda s: InventoryRepository(s).recompute_scope(
                evaluator.target_status, new_candidates=found
            )
        )
        for kind, value in found:
            self.bus.emit(
                SCOPE_CANDIDATE_FOUND,
                workspace=self.layout.name,
                data={"value": value, "kind": kind},
            )
        return counts

    # ------------------------------------------------------------- iç
    def _resolve_dns_resolver(self, adapter: Adapter, request: ScanRequest) -> ScanRequest:
        """DNS araçları: açık çözücü verilmemişse ``dns.resolver`` yapılandırması kullanılır."""
        manifest = getattr(adapter, "manifest", None)
        if manifest is None or manifest.contacts_target or "resolver" in request.options:
            return request
        configured = self.config.get("dns.resolver")
        if not configured:
            return request
        return dataclasses.replace(request, options={**request.options, "resolver": configured})

    def _resolve_wordlist(self, adapter: Adapter, request: ScanRequest) -> ScanRequest:
        manifest = getattr(adapter, "manifest", None)
        if manifest is None or not manifest.requires_wordlist:
            return request
        wl = request.options.get("wordlist")
        if not wl:
            profile = (
                request.profile if request.profile in ("fast", "standard", "deep") else ("standard")
            )
            found = self.config.wordlist(profile)
            wl = str(found) if found else None
        if not isinstance(wl, str) or not wl:
            from orbis.core.exceptions import InputError  # noqa: PLC0415

            raise InputError(
                _("Wordlist dosyası bulunamadı."),
                code="E1002",
                why=_("Yapılandırılmış wordlist yok ve SecLists tespit edilemedi."),
                fix=_("--wordlist <yol> verin veya: orbis config set wordlists.web.standard <yol>"),
            )
        options = {**request.options, "wordlist": validate_wordlist(wl)}
        return dataclasses.replace(request, options=options)

    def _elevate(self, spec: CommandSpec) -> CommandSpec | None:
        """argv'yi ``sudo -n -- <aracın mutlak yolu> ...`` biçimine getirir.

        Mutlak yol, sudo'nun secure_path'i yüzünden farklı bir ikilinin çalışmasını
        önler; önizlenen argv çalıştırılanla aynı kalır.
        """
        path = minimal_env().get("PATH")
        exe = shutil.which(spec.argv[0], path=path)
        if exe is None or shutil.which("sudo", path=path) is None:
            return None
        return dataclasses.replace(spec, argv=("sudo", "-n", "--", exe, *spec.argv[1:]))

    def requested_risk(self, tool_id: str, profile: str, raw_args: Sequence[str] = ()) -> Risk:
        """Komut kurulmadan bilinen risk (B-03): profilin riski (``custom``: ACTIVE; bilinmeyen
        profil veya içe aktarım: aracın manifest riski), ham argümanların manifestteki risk
        yükseltmeleriyle. Komut kurulunca yerine komutun kendi riski (``spec.risk``) yazılır.

        Araç artık kurulu değilse (eski bir workspace'teki plugin taraması) risk bilinemez;
        ``INTRUSIVE`` burada "bilinmiyor" anlamında bir yedek değerdir: şemadaki enum dışına
        çıkmadan en temkinli etiket."""
        manifest = getattr(self.adapters.get(tool_id), "manifest", None)
        if not isinstance(manifest, Manifest):
            return Risk.INTRUSIVE
        if profile == "custom":
            risk = Risk.ACTIVE
        else:
            known = manifest.profiles.get(profile)
            risk = known.risk if known is not None else manifest.risk
        for token in raw_args:
            key = token.split("=", 1)[0]
            if key in manifest.param_risk_overrides:
                risk = Risk.max(risk, manifest.param_risk_overrides[key])
        return risk

    def recorded_risk(self, scan: Scan) -> str:
        """Kayıtlı risk; eski sürümlerin boş bıraktığı (``""``) kayıtta, saklanan araç ve
        profilden :meth:`requested_risk` (ham argümanlar saklanmadığı için taban değer).
        Veritabanı değişmez."""
        return scan.risk or self.requested_risk(scan.tool_id, scan.profile).value

    def _reserve(self, s: Session, tool_id: str, request: ScanRequest) -> str:
        repo = ScanRepository(s)
        short_id = repo.next_short_id()
        adapter = self.adapter(tool_id)
        manifest = getattr(adapter, "manifest", None)
        repo.add(
            Scan(
                short_id=short_id,
                tool_id=tool_id,
                adapter_version=getattr(manifest, "version", "0"),
                tool_version=None,
                profile=request.profile,
                argv=[],
                targets=list(request.targets),
                test_type=getattr(getattr(manifest, "scope_test_type", None), "value", ""),
                risk=self.requested_risk(tool_id, request.profile, request.raw_args).value,
                state=ScanState.PENDING.value,
            )
        )
        self.layout.scan_dir(short_id).mkdir(parents=True, exist_ok=True, mode=0o700)
        return short_id

    def _update(self, short_id: str, **fields: object) -> None:
        def fn(s: Session) -> None:
            scan = ScanRepository(s).get(short_id)
            if scan is None:
                return
            for k, v in fields.items():
                setattr(scan, k, v)

        self.db.write(fn)

    def discard(self, prepared: PreparedScan, reason: str) -> None:
        """Hazırlanmış ama çalıştırılmayacak tarama (ör. onaylanan önizlemeyle uyuşmuyor):
        ayrılan kayıt REJECTED olarak kapanır; hiçbir süreç başlamaz."""
        if prepared.short_id is None:
            return
        if prepared.lifecycle.can(ScanState.REJECTED):
            prepared.lifecycle.to(ScanState.REJECTED)
        self._finish_rejected(prepared.short_id, reason)
        self.audit.write("scan.discarded", scan=prepared.short_id, reason=reason)

    def _finish_rejected(self, short_id: str, reason: str) -> None:
        self._update(short_id, state=ScanState.REJECTED.value, failure_reason=reason)

    def _emit_inventory(
        self, short_id: str | None, observations: int, stats: dict[str, int]
    ) -> None:
        """Tarama başına toplu olaylar (spec 6.4): gözlem sayısı ve yeni/güncellenen varlıklar."""
        common = {"workspace": self.layout.name, "correlation_id": short_id}
        if observations:
            self.bus.emit(OBSERVATION_CREATED, data={"count": observations}, **common)
        for suffix, event in (("created", ASSET_CREATED), ("updated", ASSET_UPDATED)):
            counts = {k: stats.get(f"{k}_{suffix}", 0) for k in ASSET_KINDS}
            if any(counts.values()):
                self.bus.emit(event, data=counts, **common)

    def _state_cb(self, short_id: str | None) -> Callable[[ScanState, ScanState], None]:
        def cb(old: ScanState, new: ScanState) -> None:
            self.bus.emit(
                SCAN_STATE_CHANGED,
                workspace=self.layout.name,
                correlation_id=short_id,
                data={"from": old.value, "to": new.value},
            )

        return cb

    async def _tool_version(self, tool_id: str, prepared: PreparedScan) -> str | None:
        """Önizlemedeki araç sürümü. Sağlık denetimiyle aynı yoldan gelir: sürüm sorgusunda ağa
        çıkan araçlar (``tool.go_module``) çalıştırılmaz, sürüm ikiliden okunur."""
        from orbis.plugins.health import Health, check_tool  # noqa: PLC0415 — döngüsel içe aktarma

        manifest = getattr(self.adapter(tool_id), "manifest", None)
        if manifest is None:
            return None
        exe = getattr(self.adapter(tool_id), "executable", manifest.tool.executable)
        report = await check_tool(manifest, self.engine, executable=exe, config=self.config)
        if not report.found:
            prepared.warnings.append(
                _("{exe} kurulu değil (orbis doctor).").format(exe=manifest.tool.executable)
            )
            return None
        version = report.version
        if version is None:
            prepared.warnings.append(
                _("Araç sürümü tespit edilemedi — beklenen araç olmayabilir (orbis doctor).")
                if report.status is Health.FAIL
                else _("{exe}: {message} (orbis doctor).").format(
                    exe=manifest.tool.executable, message=report.message
                )
            )
            return None
        if report.supported is False:
            prepared.warnings.append(
                _("{exe} {version} desteklenen aralık dışında ({supported}).").format(
                    exe=manifest.tool.executable,
                    version=version,
                    supported=manifest.tool.supported_versions,
                )
            )
        if prepared.short_id:
            self._update(prepared.short_id, tool_version=version)
        return version

    def _write_command_json(
        self,
        workdir: Path,
        prepared: PreparedScan,
        result: ExecResult | None,
        *,
        imported_from: str | None = None,
    ) -> None:
        data: dict[str, object] = {
            "scan": prepared.short_id,
            "tool": prepared.tool_id,
            "tool_version": prepared.tool_version,
            "profile": prepared.profile,
            "argv": list(prepared.spec.argv),
            "targets": list(prepared.spec.targets),
            "risk": prepared.spec.risk.value,
            "test_type": prepared.spec.test_type.value,
            "scope": [
                {"target": d.target, "allowed": d.allowed, "rules": list(d.matched_rule_ids)}
                for d in prepared.decisions
            ],
            "state": result.state.value if result else ScanState.CANCELLED.value,
            "exit_code": result.exit_code if result else None,
            "started_at": result.started_at.isoformat() if result and result.started_at else None,
            "finished_at": result.finished_at.isoformat()
            if result and result.finished_at
            else None,
        }
        if prepared.spec.url_pins:
            # Replay (Faz 7) ham çıktıyı yeniden ayrıştırırken sabitlenmiş URL'leri özgün ada
            # çevirmek için gerekir; yalnızca ekleme.
            data["url_pins"] = [list(p) for p in prepared.spec.url_pins]
        if imported_from is not None:
            data.update(state="IMPORTED", origin="import", imported_from=imported_from)
        (workdir / "command.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _checksums(self, workdir: Path) -> dict[str, str]:
        sums: dict[str, str] = {}
        for f in sorted(workdir.iterdir()):
            if f.is_file() and f.name != "checksums.sha256":
                sums[f.name] = sha256_file(f)
        (workdir / "checksums.sha256").write_text(
            "".join(f"{h}  {n}\n" for n, h in sums.items()), encoding="utf-8"
        )
        return sums

    def _parse_and_store(
        self,
        prepared: PreparedScan,
        workdir: Path,
        checksums: dict[str, str],
        exec_state: ScanState,
    ) -> tuple[ParseResult | None, ParseStatus, dict[str, int]]:
        short_id = prepared.short_id
        assert short_id is not None  # noqa: S101
        primary = next((o for o in prepared.spec.outputs if o.role == "primary"), None)
        if primary is None or primary.parser is None:
            return None, ParseStatus.SKIPPED, {}
        raw = workdir / primary.path
        if not raw.is_file():
            self.bus.emit(PARSE_FAILED, correlation_id=short_id, data={"reason": "missing"})
            return None, ParseStatus.FAILED, {}

        parser = get_parser(primary.parser)
        pr = _guarded(
            parser.parse(raw, ParseContext(short_id, prepared.tool_version, prepared.spec.targets))
        )
        # Sabitlenen adların ad → IP ilişkisi kaybolmasın: platform çözücüsünün yanıtı, kendi
        # kaynağıyla (orbis-resolver@1) bu taramanın gözlemi olarak kaydedilir.
        for name, addrs in prepared.pins.items():
            pr.observations.append(
                Observation(
                    OBS_DNS,
                    name,
                    {
                        "name": name,
                        "rcode": "NOERROR",
                        "a": [a for a in addrs if ":" not in a],
                        "aaaa": [a for a in addrs if ":" in a],
                        "cname": [],
                        "probe": False,
                        "wildcard": False,
                        "source": "scope-check",
                    },
                    "scope-decision",
                    "orbis-resolver@1",
                )
            )
        adapter = self.adapter(prepared.tool_id)
        refine = getattr(adapter, "refine_coverage", None)
        if callable(refine):
            prepared.coverage = refine(prepared.spec, pr.observations)
        # R5: araç kısmen başarısız olup 0 ile çıkabilir (FFUF istek hataları, 429, yanıt
        # vermeyen hedef). Adaptör ham çıktıya ve stderr'e bakarak coverage'ı düşürebilir.
        assess = getattr(adapter, "assess_coverage", None)
        if callable(assess):
            prepared.coverage = assess(prepared.spec, workdir, pr, prepared.coverage)
        # R13: sabitlenmiş (IP) URL'ler saklanmadan önce özgün ada çevrilir; coverage da
        # ad üzerinden kaydedilir (diff ve envanter ad anahtarıyla çalışır).
        pins = prepared.spec.url_pins
        if pins:
            pr.observations = [unpin_observation(o, pins) for o in pr.observations]
            prepared.coverage = [
                dataclasses.replace(c, target=unpin_url(c.target, pins)) for c in prepared.coverage
            ]
        return self._store(prepared, workdir, checksums, pr, raw, exec_state)

    def _store(
        self,
        prepared: PreparedScan,
        workdir: Path,
        checksums: dict[str, str],
        pr: ParseResult,
        raw: Path,
        exec_state: ScanState,
    ) -> tuple[ParseResult | None, ParseStatus, dict[str, int]]:
        short_id = prepared.short_id
        assert short_id is not None  # noqa: S101
        rel = str(raw.relative_to(self.layout.root))
        media_type = MEDIA_TYPES.get(raw.suffix, "application/octet-stream")

        new_ids: list[str] = []
        moved: set[str] = set()

        def store(s: Session) -> dict[str, int]:
            scan = ScanRepository(s).get(short_id)
            assert scan is not None  # noqa: S101
            ev = Evidence(
                scan_id=scan.id,
                path=rel,
                sha256=checksums.get(raw.name, sha256_file(raw)),
                size=raw.stat().st_size,
                media_type=media_type,
                role="primary",
            )
            s.add(ev)
            s.flush()
            rows = [
                ObservationRow(
                    scan_id=scan.id,
                    evidence_id=ev.id,
                    locator=o.locator,
                    parser_id=o.parser_id,
                    type=o.type,
                    subject_key=o.subject_key,
                    attributes=o.attributes,
                    observed_at=o.observed_at,
                )
                for o in pr.observations
            ]
            s.add_all(rows)
            s.flush()
            result = coverage_result(exec_state, pr.status)
            for claim in prepared.coverage:
                s.add(
                    Coverage(
                        scan_id=scan.id,
                        target_key=claim.target,
                        check=claim.check,
                        domain=claim.domain,
                        # Talep kendi sonucunu taşıyorsa (yanıt vermeyen host, kısmi hata),
                        # taramanın genel sonucuyla en kötüsü geçerli.
                        result=worst(result, claim.result),
                    )
                )
            new_ids.extend(r.id for r in rows)
            repo = InventoryRepository(s)
            out = repo.derive_from(rows, fresh=True)
            moved.update(repo.moved_services)
            return out

        stats = self.db.write(store) if pr.status is not ParseStatus.FAILED else {}
        if stats:
            # Artımlı (Faz 7 dal 6): yalnızca bu taramanın gözlemlerinin dokunduğu kayıtlar.
            # Kapsam durumları tüm envanter için yeniden hesaplanır (kurallar değişince de).
            self.recompute_scope()
            self.refresh_correlation(new_ids, moved)
            self.refresh_findings(new_ids)
            self._emit_inventory(short_id, len(pr.observations), stats)
        event = PARSE_FAILED if pr.status is ParseStatus.FAILED else PARSE_COMPLETED
        self.bus.emit(
            event,
            workspace=self.layout.name,
            correlation_id=short_id,
            data={"status": pr.status.value, "observations": len(pr.observations)},
        )
        return pr, pr.status, stats


ASSET_KINDS = ("hosts", "services", "endpoints", "technologies", "hostnames")


MEDIA_TYPES = {
    ".xml": "application/xml",
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".txt": "text/plain",
}


def _guarded(pr: ParseResult) -> ParseResult:
    """Parser çıktısı güvenilmez veridir (ADR-013): bilinmeyen tür, eksik zorunlu nitelik, JSON'a
    gitmeyen ya da sınırı aşan gözlemler kaydedilmez; ayrıştırma kısmi sayılır."""
    check = check_observations(pr.observations)
    if not check.dropped:
        return pr
    pr.observations = check.kept
    pr.warnings.extend(check.warnings)
    if pr.status is ParseStatus.OK:
        pr.status = ParseStatus.PARTIAL
    return pr


def chunks(values: Sequence[str] | Collection[str], size: int = 500) -> Iterator[list[str]]:
    """``IN (...)`` sorguları için parçalar (SQLite değişken sınırının altında)."""
    items = list(values)
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=UTC)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
