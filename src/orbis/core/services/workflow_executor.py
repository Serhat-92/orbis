"""Workflow yürütücüsü (spec 11.2–11.8).

Temel kural: workflow, doğrudan CLI kullanımına göre **hiçbir doğrulamayı atlamaz**. Her araç
görevi ``ScanService.prepare`` (adaptör girdi doğrulaması, kapsam kararı, IP sabitleme,
önizleme) ve ``ScanService.execute`` (kapsam kararı olmadan süreç yok, süreç grubu yönetimi)
yolundan geçer. Bu modül süreç başlatmaz ve adaptör çağırmaz.

Akış (görev başına)::

    WAITING_DEPS ─► BLOCKED  (bağımlılık stop ile başarısız)
                 ├► SKIPPED  (when: false)
                 └► önizleme (dry-run prepare) ─► REJECTED (kapsam/doğrulama)
                                                ├► AWAITING_APPROVAL ─► …
                                                └► RUNNING ─► gerçek prepare (argv = onaylanan)
                                                              ─► execute ─► COMPLETED …

- Onay (11.8): ``auto``/``required``/``by_risk``; MÜDAHALECİ her zaman güçlü etkileşimli onay
  ister, "tümünü onayla" ile geçilemez. Etkileşimsiz modda çalışma PAUSED olur;
  ``orbis workflow approve`` ile sürer. Her öğenin önizlemesi ve kapsam kararı ayrı kaydedilir.
- Onaylanan önizleme ile çalıştırılan komut aynı olmalı: argv (tarama dizini ``<workdir>``)
  birebir karşılaştırılır; farklıysa görev çalışmaz, yeniden onaya döner.
- Sınırlar (11.5): global eşzamanlı süreç (varsayılan 3, ``settings.max_parallel`` daraltır),
  host başına 1 aktif tarama.
- Hata (11.6): ``on_failure: stop|continue``; yalnızca ``TIMEOUT`` ve adaptörün geçici saydığı
  çıkış kodları yeniden denenir (üstel bekleme). REJECTED/DECLINED asla.
- Devam ettirme (11.7): durum her geçişte DB + ``state.json``; çökme sonrası RUNNING görevler
  INTERRUPTED olur, yarım kalan aracın süreç grubu (komut satırı doğrulanarak) sonlandırılır ve
  görev ancak onayla yeniden çalışır. COMPLETED görevler tekrar çalışmaz.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import signal
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

from orbis.adapters.base import ScanRequest
from orbis.core.exceptions import OrbisError, ScopeViolationError
from orbis.core.models.enums import Risk, ScanState
from orbis.core.services.report import ReportService
from orbis.core.services.scan import PreparedScan, ScanService
from orbis.core.services.scope import ScopeService
from orbis.core.services.workflow_runs import RunView, TaskView, WorkflowRunStore
from orbis.i18n import _
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.workflow_select import select_items
from orbis.workflow.expressions import Context, ExpressionError, StepOutcome, evaluate_when
from orbis.workflow.requests import step_request
from orbis.workflow.schema import Step, Workflow
from orbis.workflow.state import RunState, TaskState, is_terminal_run
from orbis.workflow.types import SELECT_DEFAULT_ORDER
from orbis.workspace.locks import RunLock

T = TaskState
ApprovalAnswer = Literal["yes", "all", "no", "later", "strong"]
FailureAnswer = Literal["retry", "skip", "stop", "policy"]
APPROVE_ALL_VIAS = frozenset({"workflow:approve-all", "approve-all", "interactive-all"})

# Görev bu durumlardaysa (ve yürütülmüyorsa) adımı açısından "sonuçlandı"
SETTLED = frozenset(
    {T.COMPLETED, T.SKIPPED, T.BLOCKED, T.CANCELLED, T.FAILED, T.TIMEOUT, T.REJECTED, T.DECLINED}
)
FAILURES = frozenset({T.FAILED, T.TIMEOUT, T.REJECTED, T.DECLINED, T.CANCELLED})
MAX_BACKOFF_S = 3600.0
DEFAULT_MAX_PARALLEL = 3


@dataclass(frozen=True)
class TaskPreview:
    """Onay ekranında gösterilen ve göreve kaydedilen önizleme."""

    run: str
    label: str
    step: str
    tool: str
    risk: Risk
    argv: tuple[str, ...]
    decisions: tuple[tuple[str, bool, str], ...]  # (hedef, izinli, neden)
    warnings: tuple[str, ...]
    for_each: str | None

    @property
    def intrusive(self) -> bool:
        return self.risk is Risk.INTRUSIVE


class ExecutorUI(Protocol):
    interactive: bool

    def ask_approval(self, preview: TaskPreview) -> ApprovalAnswer: ...

    def notify(self, message: str) -> None: ...


class SilentUI:
    """Etkileşimsiz: onay gereken her görevde çalışma duraklar."""

    interactive = False

    def __init__(self) -> None:
        self.messages: list[str] = []

    def ask_approval(self, preview: TaskPreview) -> ApprovalAnswer:
        return "later"

    def notify(self, message: str) -> None:
        self.messages.append(message)


@dataclass
class _Live:
    """Bir yürütmenin bellekteki durumu."""

    wf: Workflow
    run: str
    inputs: dict[str, Any]
    approve_all: set[str] = field(default_factory=set)
    asked: set[str] = field(default_factory=set)
    stop: bool = False  # kullanıcı başarısız bir görevde "durdur" dedi
    running: dict[str, asyncio.Task[None]] = field(default_factory=dict)


def _norm_argv(argv: Sequence[str], scans_dir: Path) -> list[str]:
    """Tarama dizini (``<scans>/<kimlik>``) önizlemede ve çalıştırmada farklıdır; yalnızca bu
    bölüm normalize edilir. Geri kalan her belirteç birebir karşılaştırılır."""
    pattern = re.compile(re.escape(str(scans_dir)) + r"/[0-9]{4,}")
    return [pattern.sub("<workdir>", a) for a in argv]


def host_keys(targets: Sequence[str]) -> list[str]:
    """Host başına eşzamanlılık anahtarı: URL'nin host'u, aksi hâlde hedefin kendisi."""
    keys = set()
    for t in targets:
        host = urlsplit(t).hostname if "://" in t else None
        keys.add(host or t)
    return sorted(keys)


class WorkflowExecutor:
    def __init__(
        self,
        *,
        db: Database,
        scans: ScanService,
        store: WorkflowRunStore,
        scope: ScopeService,
        reports: ReportService,
        audit: AuditLog,
        max_parallel: int = DEFAULT_MAX_PARALLEL,
        ui: ExecutorUI | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.db = db
        self.scans = scans
        self.store = store
        self.scope = scope
        self.reports = reports
        self.audit = audit
        self.max_parallel = max(1, max_parallel)
        self.ui: ExecutorUI = ui or SilentUI()
        self.sleep = sleep
        self._host_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    # ================================================================== giriş
    async def start(
        self, wf: Workflow, source: Path, inputs: Mapping[str, str] | None = None
    ) -> RunView:
        given = dict(inputs or {})
        for name, inp in wf.inputs.items():
            if name not in given and inp.default is not None:
                given[name] = inp.default
        missing = [n for n, i in wf.inputs.items() if i.required and n not in given]
        if missing:
            raise ExpressionError(
                _("zorunlu girdi verilmedi: {v0}").format(v0=", ".join(missing)),
                fix=_("--input ad=değer"),
                code="E7017",
            )
        view = self.store.create_run(wf, source, given)
        for step in wf.steps:
            if step.for_each is None:
                self.store.add_task(view.short_id, step.id)
        return await self.execute(view.short_id)

    async def execute(self, run_id: str) -> RunView:
        """Bir çalışmayı yürütür veya kaldığı yerden sürdürür (kilit altında)."""
        lock = RunLock(self.store.layout.run_dir(run_id) / "run.lock")
        lock.acquire()
        try:
            return await self._execute_locked(run_id)
        finally:
            lock.release()

    # ================================================================== kuru çalıştırma
    async def dry_run(
        self, wf: Workflow, inputs: Mapping[str, str] | None = None
    ) -> list[DryRunStep]:
        """Çalıştırmadan önizleme: çalışma kaydı ve görev oluşmaz, hiçbir süreç başlamaz.

        Yalnızca girdilerden belirlenebilen araç adımları önizlenir; ``for_each`` öğeleri ve
        ``${steps.…}`` değerleri çalışma anında belli olur, bu adımlar açıklamayla listelenir.
        """
        given = dict(inputs or {})
        for name, inp in wf.inputs.items():
            if inp.default is not None:
                given.setdefault(name, inp.default)
        out: list[DryRunStep] = []
        for step in wf.steps:
            if step.is_builtin:
                out.append(DryRunStep(step.id, step.uses, None, "builtin: çalışma anında"))
                continue
            if step.for_each is not None:
                out.append(
                    DryRunStep(
                        step.id, step.uses, None, f"her {step.for_each} öğesi için, çalışma anında"
                    )
                )
                continue
            try:
                request = step_request(step, Context(inputs=given))
                prepared = await self.scans.prepare(step.uses, request, dry_run=True)
            except (OrbisError, ValueError) as exc:
                reason = exc.what if isinstance(exc, OrbisError) else str(exc)
                out.append(DryRunStep(step.id, step.uses, None, f"önizlenemedi: {reason}"))
                continue
            preview = self._as_preview(_Live(wf, "dry-run", given), step.id, step, prepared)
            note = "" if prepared.allowed else f"REDDEDİLECEK: {prepared.rejection}"
            out.append(DryRunStep(step.id, step.uses, preview, note))
        return out

    # ================================================================== kullanıcı kararları
    def _resolve(self, run_id: str, ref: str, all_items: bool) -> list[TaskView]:
        view = self.store.get(run_id)
        by_label = [t for t in view.tasks if t.label == ref]
        if by_label:
            return by_label
        by_step = [t for t in view.tasks if t.step_id == ref]
        if not by_step:
            raise OrbisError(
                _("{run_id}: görev bulunamadı: {ref}").format(run_id=run_id, ref=ref), code="E1010"
            )
        waiting = [t for t in by_step if t.status is T.AWAITING_APPROVAL]
        if len(by_step) > 1 and not all_items:
            raise OrbisError(
                _("{ref} adımının {v1} görevi var; birini seçin veya --all kullanın.").format(
                    ref=ref, v1=len(by_step)
                ),
                fix=" · ".join(t.label for t in waiting) or None,
                code="E1010",
            )
        return waiting if all_items else by_step

    def approve(
        self, run_id: str, ref: str, *, all_items: bool = False, strong: bool = False
    ) -> list[TaskView]:
        """Onay kaydeder (çalıştırmaz; ardından ``execute`` ile sürer).

        MÜDAHALECİ görevler yalnızca güçlü etkileşimli onayla (``strong``) ve tek tek onaylanır;
        "tümünü onayla" bunları kapsamaz (spec 11.8).
        """
        tasks = self._resolve(run_id, ref, all_items)
        approved: list[TaskView] = []
        for t in tasks:
            if t.status is not T.AWAITING_APPROVAL:
                raise OrbisError(
                    _("{label} onay beklemiyor ({status}).").format(label=t.label, status=t.status),
                    code="E7018",
                )
            if _intrusive(t):
                if all_items or not strong:
                    raise OrbisError(
                        _("{label} MÜDAHALECİ: yalnızca tek tek ve güçlü onayla çalışır.").format(
                            label=t.label
                        ),
                        fix=_("orbis workflow approve {run_id} '{label}' (etkileşimli)").format(
                            run_id=run_id, label=t.label
                        ),
                        code="E7018",
                    )
                via = "interactive-strong"
            else:
                via = "approve-all" if all_items else "approve"
            self.store.update_task(run_id, t.step_id, t.item_key, approved_via=via)
            self.audit.write("workflow.approved", run=run_id, task=t.label, via=via)
            approved.append(t)
        return approved

    def decline(self, run_id: str, ref: str, *, all_items: bool = False) -> list[TaskView]:
        tasks = self._resolve(run_id, ref, all_items)
        for t in tasks:
            if t.status is not T.AWAITING_APPROVAL:
                raise OrbisError(
                    _("{label} onay beklemiyor ({status}).").format(label=t.label, status=t.status),
                    code="E7018",
                )
            self.store.transition_task(
                run_id, t.step_id, T.DECLINED, item_key=t.item_key, reason="kullanıcı reddetti"
            )
            self.audit.write("workflow.declined", run=run_id, task=t.label)
        return tasks

    def cancel(self, run_id: str) -> str:
        """Çalışmayı yürüten süreç varsa ona SIGTERM (Ctrl+C ile aynı yol); yoksa durum doğrudan
        ``CANCELLED`` olur. Dönüş: ``"signalled"`` veya ``"cancelled"``."""
        from orbis.workspace.locks import holder_pid  # noqa: PLC0415

        lock = self.store.layout.run_dir(run_id) / "run.lock"
        pid = holder_pid(lock)
        if pid is not None and pid != os.getpid() and _is_orbis(pid):
            os.kill(pid, signal.SIGTERM)
            self.audit.write("workflow.cancel_requested", run=run_id, pid=pid)
            return "signalled"
        with RunLock(lock):
            view = self.store.get(run_id)
            if is_terminal_run(view.status):
                raise OrbisError(
                    _("{run_id} zaten bitmiş ({status}).").format(
                        run_id=run_id, status=view.status
                    ),
                    code="E7018",
                )
            if view.status is RunState.RUNNING:  # yürütücü çökmüş
                view = self.store.mark_interrupted(run_id)
                self._kill_orphans(view)
            for t in self.store.get(run_id).tasks:
                if T.CANCELLED in _next(t.status):
                    self.store.transition_task(
                        run_id, t.step_id, T.CANCELLED, item_key=t.item_key, reason="iptal"
                    )
            self.store.transition_run(run_id, RunState.CANCELLED, "kullanıcı iptal etti")
        return "cancelled"

    # ================================================================== çalışma
    async def _execute_locked(self, run_id: str) -> RunView:
        wf = self.store.load_snapshot(run_id)
        view = self.store.get(run_id)
        if is_terminal_run(view.status):
            raise OrbisError(
                _("{run_id} bitmiş bir çalışma ({status}).").format(
                    run_id=run_id, status=view.status
                ),
                code="E7018",
            )
        # Kilidi biz aldık ama çalışma RUNNING görünüyor → önceki yürütücü çöktü (11.7)
        if view.status is RunState.RUNNING or any(t.status is T.RUNNING for t in view.tasks):
            if view.status is not RunState.INTERRUPTED:
                view = self.store.mark_interrupted(run_id)
            self._kill_orphans(view)
        if view.status is not RunState.RUNNING:
            view = self.store.transition_run(run_id, RunState.RUNNING)
        live = _Live(wf, run_id, dict(view.inputs))
        # "Tümünü onayla" kararı görevlerin onay yolunda saklıdır; devam ettirmede yeniden kurulur
        live.approve_all = {t.step_id for t in view.tasks if t.approved_via in APPROVE_ALL_VIAS}
        limit = min(self.max_parallel, wf.settings.max_parallel)
        sem = asyncio.Semaphore(limit)
        restore = self._install_sigterm()
        try:
            await self._loop(live, sem)
            if live.stop:  # kullanıcı başarısız görevde "durdur" dedi (11.6)
                await self._cancel_all(live, "kullanıcı durdurdu")
                return self.store.get(run_id)
        except asyncio.CancelledError:
            await self._cancel_all(live)
            raise
        finally:
            restore()
        return self._finish(live)

    async def _loop(self, live: _Live, sem: asyncio.Semaphore) -> None:
        while True:
            view = self._materialize(live)
            for t in view.tasks:
                if t.label in live.running or not self._ready(live, view, t):
                    continue
                live.running[t.label] = asyncio.create_task(self._drive(live, t, sem), name=t.label)
            if not live.running:
                return
            done, _pending = await asyncio.wait(
                set(live.running.values()), return_when=asyncio.FIRST_COMPLETED
            )
            for label in [k for k, v in live.running.items() if v in done]:
                task = live.running.pop(label)
                exc = task.exception()
                if exc is not None:
                    raise exc
            if live.stop:
                return

    def _finish(self, live: _Live) -> RunView:
        view = self.store.get(live.run)
        pending = [t for t in view.tasks if t.status in (T.AWAITING_APPROVAL, T.INTERRUPTED)]
        if pending:
            self.ui.notify(
                f"{live.run} onay bekliyor: {', '.join(t.label for t in pending)} "
                f"(orbis workflow approve {live.run} <görev>)"
            )
            return self.store.transition_run(live.run, RunState.PAUSED, "onay bekleniyor")
        failed = [t for t in view.tasks if t.status in FAILURES or t.status is T.BLOCKED]
        if failed:
            return self.store.transition_run(
                live.run, RunState.FAILED, ", ".join(f"{t.label}={t.status}" for t in failed)
            )
        return self.store.transition_run(live.run, RunState.COMPLETED)

    async def _cancel_all(self, live: _Live, reason: str = "iptal edildi") -> None:
        for task in live.running.values():
            task.cancel()
        await asyncio.gather(*live.running.values(), return_exceptions=True)
        live.running.clear()
        view = self.store.get(live.run)
        for t in view.tasks:
            if T.CANCELLED in _next(t.status):
                self.store.transition_task(
                    live.run, t.step_id, T.CANCELLED, item_key=t.item_key, reason="iptal edildi"
                )
        self.store.transition_run(live.run, RunState.CANCELLED, reason)
        self.ui.notify(f"{live.run} iptal edildi; çalışan araçlar süreç gruplarıyla sonlandırıldı.")

    def _install_sigterm(self) -> Callable[[], None]:
        """Başka terminalden ``cancel``: SIGTERM bu yürütmeyi Ctrl+C gibi iptal eder."""
        loop = asyncio.get_running_loop()
        current = asyncio.current_task()
        if current is None:
            return lambda: None
        try:
            loop.add_signal_handler(signal.SIGTERM, current.cancel)
        except (NotImplementedError, RuntimeError, ValueError):  # pragma: no cover - platform
            return lambda: None

        def restore() -> None:
            loop.remove_signal_handler(signal.SIGTERM)

        return restore

    # ================================================================== zamanlama
    def _materialize(self, live: _Live) -> RunView:
        """for_each görevlerini kaynakları sonuçlanınca oluşturur; PENDING → WAITING_DEPS."""
        view = self.store.get(live.run)
        for step in live.wf.steps:
            if step.for_each is None:
                continue
            if self._outcome(live, view, step.for_each) != "completed":
                continue
            have = {t.item_key for t in view.tasks if t.step_id == step.id}
            for key, item in self._items_of(live, view, step.for_each):
                if key not in have:
                    view = self.store.add_task(live.run, step.id, key, item=item)
        for t in view.tasks:
            if t.status is T.PENDING:
                view = self.store.transition_task(
                    live.run, t.step_id, T.WAITING_DEPS, item_key=t.item_key
                )
        return view

    def _items_of(
        self, live: _Live, view: RunView, step_id: str
    ) -> list[tuple[str, dict[str, Any]]]:
        source = live.wf.step(step_id)
        tasks = [t for t in view.tasks if t.step_id == step_id and t.status is T.COMPLETED]
        if source.uses == "builtin/select":
            out = (tasks[0].output or {}) if tasks else {}
            return [(i["key"], dict(i["fields"])) for i in out.get("items", [])]
        # Adaptör adımı üzerinde doğrudan for_each: ürettiği varsayılan varlık, kapsam içi
        scans = [str((t.output or {}).get("scan")) for t in tasks if (t.output or {}).get("scan")]
        produced = self._produces(source)
        entity = next((e for e in SELECT_DEFAULT_ORDER if e in produced), None)
        if entity is None or not scans:
            return []
        with self.db.session() as s:
            items = select_items(s, entity, scans, None, self._name_status)
        return [(i.key, i.fields) for i in items]

    def _produces(self, step: Step) -> tuple[str, ...]:
        adapter = self.scans.adapter(step.uses)
        manifest = getattr(adapter, "manifest", None)
        return tuple(getattr(manifest, "produces", ()))

    def _name_status(self, url: str) -> str:
        return self.scope.evaluator().target_status(url)

    def _step_tasks(self, view: RunView, step_id: str) -> list[TaskView]:
        return [t for t in view.tasks if t.step_id == step_id]

    def _outcome(self, live: _Live, view: RunView, step_id: str) -> str:
        """pending | completed | failed_stop | failed_continue | skipped | blocked"""
        step = live.wf.step(step_id)
        tasks = self._step_tasks(view, step_id)
        if step.for_each is not None:
            src = self._outcome(live, view, step.for_each)
            if src == "pending":
                return "pending"
            if src in ("blocked", "failed_stop"):
                return "blocked"
            if src != "completed" or not tasks:
                return "skipped"
        if any(t.status not in SETTLED or t.label in live.running for t in tasks):
            return "pending"
        if any(t.status is T.BLOCKED for t in tasks):
            return "blocked"
        if any(t.status in FAILURES for t in tasks):
            return "failed_stop" if live.wf.on_failure(step) == "stop" else "failed_continue"
        if tasks and all(t.status is T.SKIPPED for t in tasks):
            return "skipped"
        return "completed"

    def _results(self, view: RunView, step_id: str) -> int:
        return sum(int((t.output or {}).get("results", 0)) for t in self._step_tasks(view, step_id))

    def _ready(self, live: _Live, view: RunView, t: TaskView) -> bool:
        if t.status is T.WAITING_DEPS:
            step = live.wf.step(t.step_id)
            return all(self._outcome(live, view, n) != "pending" for n in step.needs)
        if t.status is T.INTERRUPTED:
            return True
        if t.status is T.AWAITING_APPROVAL:
            if t.approved_via:
                return True
            if _covered_by_approve_all(live, t):
                return True
            return self.ui.interactive and t.label not in live.asked
        return False

    # ================================================================== görev
    async def _drive(self, live: _Live, t: TaskView, sem: asyncio.Semaphore) -> None:
        step = live.wf.step(t.step_id)
        view = self.store.get(live.run)
        if t.status is T.WAITING_DEPS:
            needs = {n: self._outcome(live, view, n) for n in step.needs}
            blocked = [n for n, o in needs.items() if o in ("blocked", "failed_stop")]
            if blocked:
                self._set(live, t, T.BLOCKED, f"bağımlılık başarısız: {', '.join(blocked)}")
                return
            outcomes = {
                n: StepOutcome(_when_status(o), self._results(view, n)) for n, o in needs.items()
            }
            if not evaluate_when(step.when, outcomes):
                self._set(live, t, T.SKIPPED, "when koşulu sağlanmadı")
                return
        if t.status is T.INTERRUPTED:
            # Önceki onay yarım kalan çalıştırma içindi; yeniden çalıştırma yeni onay ister (11.7)
            self._set(live, t, T.AWAITING_APPROVAL, "yarım kaldı; yeniden çalıştırma onay ister")
            self.store.update_task(
                live.run,
                t.step_id,
                t.item_key,
                approved_via="builtin" if step.is_builtin else None,
            )
            t = self._fresh(live, t)
        if step.is_builtin:
            await self._builtin(live, t, step)
            return
        await self._adapter(live, t, step, sem)

    def _fresh(self, live: _Live, t: TaskView) -> TaskView:
        return self.store.get(live.run).task(t.step_id, t.item_key)

    def _set(
        self, live: _Live, t: TaskView, new: TaskState, reason: str = "", scan: str | None = None
    ) -> None:
        self.store.transition_task(
            live.run, t.step_id, new, item_key=t.item_key, reason=reason, scan_short_id=scan
        )
        self.ui.notify(f"{t.label}: {new}" + (f" — {reason}" if reason else ""))

    def _context(self, live: _Live, t: TaskView) -> Context:
        view = self.store.get(live.run)
        steps: dict[str, dict[str, Any]] = {}
        for s in live.wf.steps:
            tasks = self._step_tasks(view, s.id)
            if len(tasks) == 1 and s.for_each is None and tasks[0].output:
                steps[s.id] = {
                    k: v for k, v in tasks[0].output.items() if isinstance(v, (str, int))
                }
            else:
                steps[s.id] = {"count": self._results(view, s.id)}
        return Context(inputs=live.inputs, item=t.item, steps=steps)

    # ------------------------------------------------------------------ builtin
    async def _builtin(self, live: _Live, t: TaskView, step: Step) -> None:
        self._set(live, t, T.RUNNING)
        try:
            output = (
                self._select(live, step)
                if step.uses == "builtin/select"
                else self._report(live, step)
            )
        except OrbisError as exc:
            self._set(live, t, T.FAILED, exc.what)
            return
        self.store.update_task(live.run, t.step_id, t.item_key, output=output)
        self._set(live, t, T.COMPLETED)

    def _select(self, live: _Live, step: Step) -> dict[str, Any]:
        w = step.with_
        source = live.wf.step(str(w["from"]))
        view = self.store.get(live.run)
        src_tasks = [t for t in self._step_tasks(view, source.id) if t.status is T.COMPLETED]
        entity = w.get("entity")
        if source.uses == "builtin/select":
            parent = (src_tasks[0].output or {}) if src_tasks else {}
            scans = list(parent.get("scans", []))
            entity = entity or parent.get("entity")
        else:
            scans = [
                str((t.output or {})["scan"]) for t in src_tasks if (t.output or {}).get("scan")
            ]
            if entity is None:
                produced = self._produces(source)
                entity = next((e for e in SELECT_DEFAULT_ORDER if e in produced), None)
        if entity is None:
            raise OrbisError(
                _("{id}: seçilecek varlık belirlenemedi").format(id=step.id), code="E7012"
            )
        with self.db.session() as s:
            items = select_items(s, str(entity), scans, w.get("where"), self._name_status)
        self.audit.write(
            "workflow.select",
            run=live.run,
            step=step.id,
            entity=entity,
            scans=scans,
            selected=[i.key for i in items],
        )
        return {
            "entity": entity,
            "scans": scans,
            "results": len(items),
            "count": len(items),
            "items": [{"key": i.key, "fields": i.fields} for i in items],
        }

    def _report(self, live: _Live, step: Step) -> dict[str, Any]:
        name = f"{live.run}-{step.id}".lower()
        view = self.store.get(live.run)
        summary = {
            "run": live.run,
            "workflow": f"{live.wf.id} v{live.wf.version}",
            "tasks": [
                {
                    "task": t.label,
                    "status": t.status.value,
                    "attempts": t.attempts,
                    "scan": t.scan_short_id,
                    "reason": t.reason,
                }
                for t in view.tasks
                if t.step_id != step.id
            ],
        }
        result = self.reports.generate("md", name=name, workflow=summary)
        return {
            "report": str(result.path.relative_to(self.store.layout.root)),
            "sha256": result.sha256,
            "results": 1,
        }

    # ------------------------------------------------------------------ adaptör
    async def _adapter(self, live: _Live, t: TaskView, step: Step, sem: asyncio.Semaphore) -> None:
        try:
            request = step_request(step, self._context(live, t))
        except (ExpressionError, ValueError) as exc:
            reason = exc.what if isinstance(exc, OrbisError) else str(exc)
            self._set(live, t, T.REJECTED, f"girdi: {reason}")
            return
        if t.status is T.WAITING_DEPS:
            preview = await self._preview(live, t, step, request)
            if preview is None:
                return
            if self._needs_approval(step, preview):
                self._set(live, t, T.AWAITING_APPROVAL, "onay bekliyor")
                t = self._fresh(live, t)
            else:
                self.store.update_task(
                    live.run, t.step_id, t.item_key, approved_via="workflow:auto"
                )
                t = self._fresh(live, t)
        if t.status is T.AWAITING_APPROVAL:
            via = await self._approval(live, t, step, request)
            if via is None:
                return
        await self._run_attempts(live, self._fresh(live, t), step, request, sem)
        await self._after_failure(live, t, step, request, sem)

    async def _after_failure(
        self, live: _Live, t: TaskView, step: Step, request: ScanRequest, sem: asyncio.Semaphore
    ) -> None:
        """Spec 11.6: son başarısızlıkta kullanıcıya yeniden dene / atla / durdur sorulur
        (etkileşimli modda). Kapsam reddi ve kullanıcı reddi asla yeniden denenmez."""
        ask = getattr(self.ui, "ask_failure", None)
        while self.ui.interactive and callable(ask):
            t = self._fresh(live, t)
            if t.status not in (T.FAILED, T.TIMEOUT):
                return
            answer: FailureAnswer = await asyncio.to_thread(ask, t.label, t.status.value, t.reason)
            self.audit.write("workflow.failure_decision", run=live.run, task=t.label, answer=answer)
            if answer == "retry":
                await self._run_attempts(
                    live, t, step, request, sem
                )  # kullanıcı kararıyla bir deneme daha
                continue
            if answer == "skip":
                self._set(live, t, T.SKIPPED, "kullanıcı atladı")
            elif answer == "stop":
                live.stop = True
            return

    async def _preview(
        self, live: _Live, t: TaskView, step: Step, request: ScanRequest
    ) -> TaskPreview | None:
        try:
            prepared = await self.scans.prepare(step.uses, request, dry_run=True)
        except OrbisError as exc:
            self._set(live, t, T.REJECTED, f"doğrulama: {exc}")
            return None
        preview = self._as_preview(live, t.label, step, prepared)
        self._save_preview(live, t, preview, prepared)
        if not prepared.allowed:
            self._set(live, t, T.REJECTED, f"kapsam: {prepared.rejection}")
            return None
        return preview

    def _as_preview(
        self, live: _Live, label: str, step: Step, prepared: PreparedScan
    ) -> TaskPreview:
        return TaskPreview(
            run=live.run,
            label=label,
            step=step.id,
            tool=step.uses,
            risk=prepared.spec.risk,
            argv=tuple(_norm_argv(prepared.spec.argv, self.scans.layout.scans_dir)),
            decisions=tuple((d.target, d.allowed, d.reason) for d in prepared.decisions),
            warnings=tuple(prepared.warnings),
            for_each=step.for_each,
        )

    def _save_preview(
        self, live: _Live, t: TaskView, preview: TaskPreview, prepared: PreparedScan
    ) -> None:
        data = {
            "argv": list(preview.argv),
            "targets": list(prepared.spec.targets),
            "risk": preview.risk.value,
            "decisions": [list(d) for d in preview.decisions],
        }
        self.store.update_task(live.run, t.step_id, t.item_key, preview=data, approved_via=None)
        self.audit.write(
            "workflow.preview",
            run=live.run,
            task=t.label,
            argv=list(preview.argv),
            decisions=data["decisions"],
            risk=preview.risk.value,
        )

    @staticmethod
    def _needs_approval(step: Step, preview: TaskPreview) -> bool:
        if preview.intrusive:
            return True
        if step.approval == "required":
            return True
        if step.approval == "by_risk":
            return preview.risk.rank >= Risk.ACTIVE.rank
        return False

    async def _approval(
        self, live: _Live, t: TaskView, step: Step, request: ScanRequest
    ) -> str | None:
        if t.approved_via:
            return t.approved_via
        intrusive = _intrusive(t)
        if _covered_by_approve_all(live, t):
            via = "workflow:approve-all"
        else:
            if not self.ui.interactive or t.label in live.asked:
                return None
            live.asked.add(t.label)
            preview = self._stored_preview(live, t, step)
            answer = await asyncio.to_thread(self.ui.ask_approval, preview)
            if answer == "later":
                return None
            if answer == "no":
                self._set(live, t, T.DECLINED, "kullanıcı reddetti")
                self.audit.write("workflow.declined", run=live.run, task=t.label)
                return None
            if intrusive and answer != "strong":
                self._set(live, t, T.DECLINED, "MÜDAHALECİ adım güçlü onay ister")
                return None
            if answer == "all" and not intrusive:
                live.approve_all.add(step.id)
            via = (
                "interactive-strong"
                if intrusive
                else ("interactive-all" if answer == "all" else "interactive")
            )
        self.store.update_task(live.run, t.step_id, t.item_key, approved_via=via)
        self.audit.write("workflow.approved", run=live.run, task=t.label, via=via)
        return via

    def _stored_preview(self, live: _Live, t: TaskView, step: Step) -> TaskPreview:
        p = t.preview or {}
        return TaskPreview(
            run=live.run,
            label=t.label,
            step=step.id,
            tool=step.uses,
            risk=Risk(p.get("risk", Risk.ACTIVE.value)),
            argv=tuple(p.get("argv", ())),
            decisions=tuple(tuple(d) for d in p.get("decisions", ())),
            warnings=(),
            for_each=step.for_each,
        )

    async def _run_attempts(
        self,
        live: _Live,
        t: TaskView,
        step: Step,
        request: ScanRequest,
        sem: asyncio.Semaphore,
    ) -> None:
        """En az bir deneme; ardından ``retry`` politikasına göre geçici hatalarda tekrar."""
        approved = list((t.preview or {}).get("argv", []))
        via = t.approved_via or "workflow:auto"
        retry = step.retry
        keys = host_keys((t.preview or {}).get("targets", request.targets))
        while True:
            outcome = await self._attempt(live, t, step, request, sem, keys, approved, via)
            t = self._fresh(live, t)
            if outcome is None:
                return
            if retry is None or t.attempts >= retry.max_attempts:
                return
            transient = (t.status is T.TIMEOUT and "TIMEOUT" in retry.on) or (
                t.status is T.FAILED
                and "TRANSIENT_EXIT" in retry.on
                and outcome.exit_code in self._transient_codes(step)
            )
            if not transient:
                return
            delay = min(retry.backoff_seconds * (2 ** (t.attempts - 1)), MAX_BACKOFF_S)
            self.ui.notify(
                f"{t.label}: yeniden denenecek ({t.attempts}/{retry.max_attempts}), {delay:.0f} sn"
            )
            await self.sleep(delay)

    def _transient_codes(self, step: Step) -> frozenset[int]:
        manifest = getattr(self.scans.adapter(step.uses), "manifest", None)
        codes = getattr(getattr(manifest, "execution", None), "transient_exit_codes", ())
        return frozenset(codes)

    async def _attempt(
        self,
        live: _Live,
        t: TaskView,
        step: Step,
        request: ScanRequest,
        sem: asyncio.Semaphore,
        keys: list[str],
        approved: list[str],
        via: str,
    ) -> _Attempt | None:
        locks = [self._host_locks[k] for k in keys]  # sıralı: kilitlenme yok
        async with contextlib.AsyncExitStack() as stack:
            for lock in locks:
                await stack.enter_async_context(lock)
            await stack.enter_async_context(sem)
            self._set(live, t, T.RUNNING)
            try:
                prepared = await self.scans.prepare(step.uses, request)
            except OrbisError as exc:
                self._set(live, t, T.REJECTED, f"doğrulama: {exc}")
                return None
            if not prepared.allowed:
                self._set(live, t, T.REJECTED, f"kapsam: {prepared.rejection}", prepared.short_id)
                return None
            actual = _norm_argv(prepared.spec.argv, self.scans.layout.scans_dir)
            if approved and actual != approved:
                self.scans.discard(prepared, "workflow: komut onaylanan önizlemeden farklı")
                self._set(live, t, T.INTERRUPTED, "komut onaylanan önizlemeden farklı")
                self.store.update_task(live.run, t.step_id, t.item_key, approved_via=None)
                self._save_preview(
                    live, t, self._as_preview(live, t.label, step, prepared), prepared
                )
                self._set(live, t, T.AWAITING_APPROVAL, "önizleme değişti; yeniden onay")
                return None
            self.store.update_task(live.run, t.step_id, t.item_key, scan_short_id=prepared.short_id)

            def spawned(pid: int) -> None:
                self.store.update_task(live.run, t.step_id, t.item_key, pgid=pid)

            # İptalde (CancelledError) pgid bilerek bırakılır: süreç grubunu motor sonlandırır;
            # çökmede ise devam ettirme bu kimlikle yetim süreci bulur.
            try:
                out = await self.scans.execute(prepared, approved_via=via, on_spawn=spawned)
            except ScopeViolationError as exc:
                self.store.update_task(live.run, t.step_id, t.item_key, pgid=None)
                self._set(live, t, T.REJECTED, f"kapsam: {exc.what}", prepared.short_id)
                return None
            except OrbisError as exc:
                self.store.update_task(live.run, t.step_id, t.item_key, pgid=None)
                self._set(live, t, T.FAILED, str(exc), prepared.short_id)
                return _Attempt(None)
            self.store.update_task(live.run, t.step_id, t.item_key, pgid=None)
        exit_code = out.exec_result.exit_code if out.exec_result else None
        if out.state is ScanState.COMPLETED:
            results = len(out.parse_result.observations) if out.parse_result else 0
            self.store.update_task(
                live.run,
                t.step_id,
                t.item_key,
                output={"scan": out.short_id, "results": results, "parse": out.parse_status.value},
            )
            self._set(live, t, T.COMPLETED, "", out.short_id)
        elif out.state is ScanState.TIMEOUT:
            self._set(live, t, T.TIMEOUT, "zaman aşımı", out.short_id)
        else:
            reason = (
                out.exec_result.failure_reason if out.exec_result else None
            ) or out.state.value
            self._set(live, t, T.FAILED, f"{reason} (çıkış {exit_code})", out.short_id)
        return _Attempt(exit_code)

    # ================================================================== devam ettirme
    def _kill_orphans(self, view: RunView) -> None:
        """Çökmeden kalan araç süreç grupları: komut satırı doğrulanarak sonlandırılır."""
        for t in view.tasks:
            if t.pgid is None:
                continue
            exe = Path(str((t.preview or {}).get("argv", [""])[0])).name
            if _group_matches(t.pgid, exe):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(t.pgid, signal.SIGTERM)
                    deadline = time.monotonic() + 3
                    while time.monotonic() < deadline and _alive(t.pgid):
                        time.sleep(0.05)
                    if _alive(t.pgid):
                        os.killpg(t.pgid, signal.SIGKILL)
                self.audit.write(
                    "workflow.orphan_killed", run=view.short_id, task=t.label, pgid=t.pgid
                )
            self.store.update_task(view.short_id, t.step_id, t.item_key, pgid=None)


@dataclass(frozen=True)
class DryRunStep:
    step: str
    uses: str
    preview: TaskPreview | None
    note: str = ""


@dataclass(frozen=True)
class _Attempt:
    exit_code: int | None


def _next(state: TaskState) -> frozenset[TaskState]:
    from orbis.workflow.state import TASK_TRANSITIONS  # noqa: PLC0415

    return TASK_TRANSITIONS[state]


def _covered_by_approve_all(live: _Live, t: TaskView) -> bool:
    """ "Tümünü onayla" yalnızca o adımın hiç başlamamış, MÜDAHALECİ olmayan görevlerini kapsar;
    yarım kalıp yeniden çalışacak görev (deneme > 0) her zaman kendi onayını ister (11.7)."""
    return t.step_id in live.approve_all and not _intrusive(t) and t.attempts == 0


def _intrusive(t: TaskView) -> bool:
    return (t.preview or {}).get("risk") == Risk.INTRUSIVE.value


def _when_status(outcome: str) -> Literal["completed", "failed", "skipped"]:
    if outcome == "completed":
        return "completed"
    if outcome == "skipped":
        return "skipped"
    return "failed"


def _is_orbis(pid: int) -> bool:
    """pid yeniden kullanımına karşı: sinyal yalnızca bir orbis sürecine gönderilir."""
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False
    return b"orbis" in cmdline


def _alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _group_matches(pgid: int, exe: str) -> bool:
    """pid yeniden kullanımına karşı: grubun lideri gerçekten o araç mı (Linux /proc)."""
    if not exe or not _alive(pgid):
        return False
    cmdline = Path(f"/proc/{pgid}/cmdline")
    try:
        args = cmdline.read_bytes().split(b"\0")[:2]
    except OSError:
        return False
    # Yorumlanan betikler (#!) için ilk argüman yorumlayıcıdır; araç adı ikinci argümandadır
    return any(Path(a.decode(errors="replace")).name == exe for a in args)
