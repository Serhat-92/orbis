"""ScanService: adaptör seçimi → komut → önizleme → onay → yürütme → ayrıştırma
→ envantere aktarma (spec 6.4)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import re
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from aracim.adapters.base import Adapter, CommandSpec, CoverageClaim, ParamExplanation, ScanRequest
from aracim.core.events import (
    PARSE_COMPLETED,
    PARSE_FAILED,
    SCAN_OUTPUT_LINE,
    SCAN_STATE_CHANGED,
    EventBus,
)
from aracim.core.exceptions import (
    AdapterNotFoundError,
    ExecutionError,
    PrivilegeError,
    ScopeViolationError,
    ToolNotFoundError,
)
from aracim.core.models.enums import ParseStatus, Risk, ScanState
from aracim.core.services.scope import ScopeService
from aracim.execution.lifecycle import Lifecycle
from aracim.execution.process import is_root, minimal_env
from aracim.execution.runner import ExecResult, ExecutionEngine, sha256_file
from aracim.parsers.base import ParseContext, ParseResult, get_parser
from aracim.plugins.manifest import version_satisfies
from aracim.scope.evaluator import ScopeDecision
from aracim.security.audit import AuditLog
from aracim.storage.database import Database
from aracim.storage.repositories.inventory import InventoryRepository
from aracim.storage.repositories.scans import ScanRepository
from aracim.storage.tables import Coverage, Evidence, ObservationRow, Scan
from aracim.workspace.layout import WorkspaceLayout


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
    ) -> None:
        self.layout = layout
        self.db = db
        self.scope = scope
        self.audit = audit
        self.adapters = adapters
        self.engine = engine or ExecutionEngine()
        self.bus = bus or EventBus()
        self.root_check = root_check

    def adapter(self, tool_id: str) -> Adapter:
        try:
            return self.adapters[tool_id]
        except KeyError:
            raise AdapterNotFoundError(
                f"Adaptör bulunamadı: {tool_id}", fix=f"Mevcut: {', '.join(self.adapters)}"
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
            spec = adapter.build(request, workdir)
        except Exception as exc:
            lifecycle.to(ScanState.REJECTED)
            if short_id:
                self._finish_rejected(short_id, f"validation: {exc}")
            raise

        decisions = [
            self.scope.check(t, spec.test_type, ports=spec.ports, scan=short_id)
            for t in spec.targets
        ]
        explanations = adapter.explain(spec)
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
                            "Yalnızca bu araç süreci root yetkisiyle çalışır (önbellekteki sudo "
                            "kimliği; parola sorulmaz)",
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
        for d in decisions:
            prepared.warnings.extend(d.warnings)
        if elevate and not spec.requires_root:
            prepared.warnings.append("--sudo yok sayıldı: komut root gerektirmiyor.")
        if elevated:
            prepared.warnings.append(
                "Bu komut sudo ile root yetkisinde çalışacak; toplu onay (--yes) kullanılamaz."
            )
        if spec.raw_args:
            prepared.warnings.append(
                "Ham argümanlar (--raw-args) kullanılıyor: " + " ".join(spec.raw_args)
            )

        prepared.tool_version = await self._tool_version(tool_id, prepared)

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
        return prepared

    def decline(self, prepared: PreparedScan) -> None:
        prepared.lifecycle.to(ScanState.DECLINED)
        self.audit.write("approval", scan=prepared.short_id, decision="declined")
        if prepared.short_id:
            self._update(prepared.short_id, state=ScanState.DECLINED.value)

    # ------------------------------------------------------------ yürütme
    async def execute(
        self, prepared: PreparedScan, *, approved_via: str = "interactive"
    ) -> ScanOutcome:
        if prepared.short_id is None:
            raise ExecutionError("Dry-run önizlemesi çalıştırılamaz.")
        if not prepared.allowed:
            raise ScopeViolationError(
                f"Tarama reddedildi: {prepared.rejection}",
                fix="aracim scope check <hedef> ile kararın nedenini inceleyin.",
            )
        if prepared.needs_strong_confirmation and approved_via != "interactive-strong":
            raise ExecutionError(
                "MÜDAHALECİ işlemler toplu onayla (--yes) çalıştırılamaz.",
                fix="Komutu --yes olmadan çalıştırıp onay metnini yazın.",
            )
        if prepared.spec.requires_root and not self.root_check() and not prepared.elevated:
            raise PrivilegeError("Root gerektiren parametreler; platform root olarak çalışmaz.")
        if prepared.elevated:
            if not approved_via.startswith("interactive"):
                raise PrivilegeError(
                    "sudo ile yükseltilen işlemler toplu onayla (--yes) çalıştırılamaz.",
                    why="Ayrıcalık yükseltme açık kullanıcı onayı gerektirir (T11).",
                )
            await self.check_sudo()

        short_id = prepared.short_id
        spec = prepared.spec
        workdir = self.layout.scan_dir(short_id)
        lifecycle = prepared.lifecycle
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

        try:
            result = await self.engine.run(spec, prepared.decisions, workdir, on_line=on_line)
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
            parse_result, parse_status, stats = self._parse_and_store(prepared, workdir, checksums)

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
            rc, _ = await self.engine.probe(["sudo", "-n", "true"], timeout_s=5)
        except ToolNotFoundError as exc:
            raise PrivilegeError("sudo bulunamadı.") from exc
        if rc != 0:
            raise PrivilegeError(
                "sudo kimliği önbellekte değil.",
                fix="Önce terminalde `sudo -v` çalıştırın, sonra komutu tekrarlayın.",
            )

    # ------------------------------------------------------------- iç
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
                risk="",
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

    def _finish_rejected(self, short_id: str, reason: str) -> None:
        self._update(short_id, state=ScanState.REJECTED.value, failure_reason=reason)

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
        manifest = getattr(self.adapter(tool_id), "manifest", None)
        if manifest is None:
            return None
        try:
            _rc, out = await self.engine.probe(
                [manifest.tool.executable, *manifest.tool.version_command]
            )
        except ToolNotFoundError:
            prepared.warnings.append(f"{manifest.tool.executable} kurulu değil (aracim doctor).")
            return None
        m = re.search(manifest.tool.version_regex, out)
        if not m:
            prepared.warnings.append("Araç sürümü tespit edilemedi.")
            return None
        version = m.group(1)
        if not version_satisfies(version, manifest.tool.supported_versions):
            prepared.warnings.append(
                f"{manifest.tool.executable} {version} desteklenen aralık dışında "
                f"({manifest.tool.supported_versions})."
            )
        if prepared.short_id:
            self._update(prepared.short_id, tool_version=version, risk=prepared.spec.risk.value)
        return version

    def _write_command_json(
        self, workdir: Path, prepared: PreparedScan, result: ExecResult | None
    ) -> None:
        data = {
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
        self, prepared: PreparedScan, workdir: Path, checksums: dict[str, str]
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
        pr = parser.parse(raw, ParseContext(short_id, prepared.tool_version, prepared.spec.targets))
        rel = str(raw.relative_to(self.layout.root))

        def store(s: Session) -> dict[str, int]:
            scan = ScanRepository(s).get(short_id)
            assert scan is not None  # noqa: S101
            ev = Evidence(
                scan_id=scan.id,
                path=rel,
                sha256=checksums.get(raw.name, sha256_file(raw)),
                size=raw.stat().st_size,
                media_type="application/xml",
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
            result = "complete" if pr.status is ParseStatus.OK else "partial"
            for claim in prepared.coverage:
                s.add(
                    Coverage(
                        scan_id=scan.id,
                        target_key=claim.target,
                        check=claim.check,
                        domain=claim.domain,
                        result=result,
                    )
                )
            return InventoryRepository(s).derive_from(rows)

        stats = self.db.write(store) if pr.status is not ParseStatus.FAILED else {}
        event = PARSE_FAILED if pr.status is ParseStatus.FAILED else PARSE_COMPLETED
        self.bus.emit(
            event,
            workspace=self.layout.name,
            correlation_id=short_id,
            data={"status": pr.status.value, "observations": len(pr.observations)},
        )
        return pr, pr.status, stats
