"""Workflow çalışma ve görev durumunun kalıcılığı (spec 11.6, 11.7).

- Durumun **tek doğru kaynağı veritabanıdır**. Her geçiş durum makinesinden geçer
  (``workflow/state.py``); geçersiz geçiş hiçbir şey yazmadan reddedilir.
- Her geçişte ``workflows/runs/<R-xxxx>/state.json`` atomik olarak yeniden yazılır
  (geçici dosya + ``fsync`` + ``os.replace``): insan ve kurtarma için ayna. Ayna, işlem
  (transaction) içinde commit'ten **önce** yazılır: yazılamazsa geçiş geri alınır, yani başarılı
  her geçişin aynası günceldir. Yarım yazılmış ``state.json`` oluşamaz. Commit'in kendisi
  başarısız olursa (nadir) ayna bir adım önde kalabilir; ``rewrite_mirror`` veritabanından
  yeniden üretir.
- Çalışma başlarken workflow dosyasının **bayt bayt kopyası** run dizinine yazılır ve özeti
  saklanır; kaynak dosya sonradan değişse de devam ettirme aynı tanımı kullanır.
- Hiçbir şey çalıştırmaz.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbis.core.events import (
    APPROVAL_REQUESTED,
    WORKFLOW_RUN_STATE_CHANGED,
    WORKFLOW_TASK_STATE_CHANGED,
    EventBus,
)
from orbis.core.exceptions import InputError, OrbisError
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.tables import WorkflowRun, WorkflowTask
from orbis.workflow.loader import parse_workflow
from orbis.workflow.schema import Workflow
from orbis.workflow.state import (
    RunState,
    TaskState,
    check_run,
    check_task,
    is_terminal_run,
    is_terminal_task,
)
from orbis.workspace.atomic import atomic_write_bytes, atomic_write_text
from orbis.workspace.layout import WorkspaceLayout

SNAPSHOT_NAME = "workflow.yaml"
STATE_NAME = "state.json"
STATE_SCHEMA = 1


class RunNotFoundError(InputError):
    code = "E1010"


class SnapshotMismatchError(OrbisError):
    code = "E7019"


@dataclass(frozen=True)
class TaskView:
    step_id: str
    item_key: str
    status: TaskState
    attempts: int
    scan_short_id: str | None
    reason: str
    item: Mapping[str, Any] | None = None
    output: Mapping[str, Any] | None = None
    preview: Mapping[str, Any] | None = None
    approved_via: str | None = None
    pgid: int | None = None

    @property
    def label(self) -> str:
        return f"{self.step_id}[{self.item_key}]" if self.item_key else self.step_id


@dataclass(frozen=True)
class RunView:
    short_id: str
    workflow_id: str
    workflow_version: int
    workflow_sha256: str
    status: RunState
    inputs: Mapping[str, Any]
    reason: str
    tasks: Sequence[TaskView]
    created_at: datetime | None = None
    finished_at: datetime | None = None

    def task(self, step_id: str, item_key: str = "") -> TaskView:
        for t in self.tasks:
            if t.step_id == step_id and t.item_key == item_key:
                return t
        raise KeyError((step_id, item_key))


def _iso(value: Any) -> str | None:
    """Her zaman açık UTC: SQLite saat dilimini saklamaz, oturumdaki nesne ise saklar."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return str(value.astimezone(UTC).isoformat())


class WorkflowRunStore:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        audit: AuditLog,
        bus: EventBus | None = None,
    ) -> None:
        self.db = db
        self.layout = layout
        self.audit = audit
        self.bus = bus or EventBus()

    # ------------------------------------------------------------------ yardımcılar
    def _run(self, s: Session, short_id: str) -> WorkflowRun:
        run = s.scalar(select(WorkflowRun).where(WorkflowRun.short_id == short_id))
        if run is None:
            raise RunNotFoundError(
                _("Workflow çalışması bulunamadı: {short_id}").format(short_id=short_id)
            )
        return run

    def _task(self, s: Session, run: WorkflowRun, step_id: str, item_key: str) -> WorkflowTask:
        task = s.scalar(
            select(WorkflowTask).where(
                WorkflowTask.run_id == run.id,
                WorkflowTask.step_id == step_id,
                WorkflowTask.item_key == item_key,
            )
        )
        if task is None:
            label = f"{step_id}[{item_key}]" if item_key else step_id
            raise InputError(
                _("{short_id}: görev bulunamadı: {label}").format(
                    short_id=run.short_id, label=label
                ),
                code="E1010",
            )
        return task

    @staticmethod
    def _next_short_id(s: Session) -> str:
        n = s.scalar(select(func.count()).select_from(WorkflowRun)) or 0
        while True:
            n += 1
            sid = f"R-{n:04d}"
            if s.scalar(select(WorkflowRun.id).where(WorkflowRun.short_id == sid)) is None:
                return sid

    @staticmethod
    def _view(run: WorkflowRun) -> RunView:
        return RunView(
            short_id=run.short_id,
            workflow_id=run.workflow_id,
            workflow_version=run.workflow_version,
            workflow_sha256=run.workflow_sha256,
            status=RunState(run.status),
            inputs=dict(run.inputs or {}),
            reason=run.reason,
            created_at=run.created_at,
            finished_at=run.finished_at,
            tasks=[
                WorkflowRunStore._task_view(t)
                for t in sorted(run.tasks, key=lambda x: (x.created_at, x.step_id, x.item_key))
            ],
        )

    @staticmethod
    def _task_view(t: WorkflowTask) -> TaskView:
        return TaskView(
            t.step_id,
            t.item_key,
            TaskState(t.status),
            t.attempts,
            t.scan_short_id,
            t.reason,
            item=t.item,
            output=t.output,
            preview=t.preview,
            approved_via=t.approved_via,
            pgid=t.pgid,
        )

    @staticmethod
    def _state_doc(run: WorkflowRun) -> dict[str, Any]:
        return {
            "schema": STATE_SCHEMA,
            "run": {
                "id": run.short_id,
                "workflow": {
                    "id": run.workflow_id,
                    "version": run.workflow_version,
                    "sha256": run.workflow_sha256,
                    "snapshot": SNAPSHOT_NAME,
                },
                "status": run.status,
                "reason": run.reason,
                "inputs": run.inputs or {},
                "created_at": _iso(run.created_at),
                "updated_at": _iso(run.updated_at),
                "started_at": _iso(run.started_at),
                "finished_at": _iso(run.finished_at),
            },
            "tasks": [
                {
                    "step": t.step_id,
                    "item": t.item_key,
                    "status": t.status,
                    "attempts": t.attempts,
                    "scan": t.scan_short_id,
                    "reason": t.reason,
                    "item_data": t.item,
                    "output": t.output,
                    "approved_via": t.approved_via,
                    "pgid": t.pgid,
                    "started_at": _iso(t.started_at),
                    "finished_at": _iso(t.finished_at),
                }
                for t in sorted(run.tasks, key=lambda x: (x.created_at, x.step_id, x.item_key))
            ],
        }

    def _mirror(self, s: Session, run: WorkflowRun) -> None:
        s.flush()
        s.refresh(run)
        doc = json.dumps(self._state_doc(run), ensure_ascii=False, indent=2, sort_keys=False)
        atomic_write_text(self.layout.run_dir(run.short_id) / STATE_NAME, doc + "\n")

    # ------------------------------------------------------------------ çalışma
    def create_run(
        self, wf: Workflow, source: Path, inputs: Mapping[str, str] | None = None
    ) -> RunView:
        """Kaynak dosyanın bayt bayt kopyasını alır; kopya aynı workflow'a ayrıştırılmalı."""
        data = source.read_bytes()
        if parse_workflow(data.decode("utf-8"), source.name) != wf:
            raise SnapshotMismatchError(
                _("{name} doğrulandıktan sonra değişmiş; çalışma başlatılmadı.").format(
                    name=source.name
                ),
                fix=_("Dosyayı yeniden doğrulayıp tekrar deneyin."),
            )
        digest = hashlib.sha256(data).hexdigest()

        def fn(s: Session) -> RunView:
            now = utcnow()
            run = WorkflowRun(
                short_id=self._next_short_id(s),
                workflow_id=wf.id,
                workflow_version=wf.version,
                workflow_sha256=digest,
                source_path=str(source),
                inputs=dict(inputs or {}),
                status=RunState.PENDING.value,
                reason="",
                created_at=now,
                updated_at=now,
            )
            s.add(run)
            s.flush()
            run_dir = self.layout.run_dir(run.short_id)
            atomic_write_bytes(run_dir / SNAPSHOT_NAME, data)
            self._mirror(s, run)
            return self._view(run)

        view = self.db.write(fn)
        self.audit.write(
            "workflow.run_created",
            run=view.short_id,
            workflow=f"{wf.id}@{wf.version}",
            sha256=digest,
            inputs=dict(inputs or {}),
        )
        return view

    def load_snapshot(self, short_id: str) -> Workflow:
        """Çalışmanın kendi kopyası; özeti kayıtla eşleşmezse reddedilir."""
        with self.db.session() as s:
            run = self._run(s, short_id)
            expected = run.workflow_sha256
        path = self.layout.run_dir(short_id) / SNAPSHOT_NAME
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SnapshotMismatchError(
                _("{short_id}: çalışma kopyası değiştirilmiş ({SNAPSHOT_NAME}).").format(
                    short_id=short_id, SNAPSHOT_NAME=SNAPSHOT_NAME
                ),
                why=_("Devam ettirme yalnızca başlangıçtaki tanımla yapılır."),
            )
        return parse_workflow(data.decode("utf-8"), f"{short_id}/{SNAPSHOT_NAME}")

    def get(self, short_id: str) -> RunView:
        with self.db.session() as s:
            return self._view(self._run(s, short_id))

    def list(self) -> list[RunView]:
        with self.db.session() as s:
            runs = s.scalars(
                select(WorkflowRun).order_by(WorkflowRun.created_at, WorkflowRun.short_id)
            ).all()
            return [self._view(r) for r in runs]

    def transition_run(self, short_id: str, new: RunState, reason: str = "") -> RunView:
        def fn(s: Session) -> tuple[RunView, str]:
            run = self._run(s, short_id)
            old = RunState(run.status)
            check_run(old, new)
            now = utcnow()
            run.status = new.value
            run.reason = reason
            run.updated_at = now
            if new is RunState.RUNNING and run.started_at is None:
                run.started_at = now
            if is_terminal_run(new):
                run.finished_at = now
            self._mirror(s, run)
            return self._view(run), old.value

        view, old = self.db.write(fn)
        self.audit.write("workflow.run_state", run=short_id, old=old, new=new.value, reason=reason)
        self.bus.emit(
            WORKFLOW_RUN_STATE_CHANGED,
            workspace=self.layout.name,
            correlation_id=short_id,
            data={"run": short_id, "old": old, "new": new.value, "reason": reason},
        )
        return view

    # ------------------------------------------------------------------ görev
    def add_task(
        self,
        short_id: str,
        step_id: str,
        item_key: str = "",
        item: Mapping[str, Any] | None = None,
    ) -> RunView:
        def fn(s: Session) -> RunView:
            run = self._run(s, short_id)
            if is_terminal_run(RunState(run.status)):
                raise InputError(
                    _("{short_id} bitmiş bir çalışma ({status}); görev eklenemez.").format(
                        short_id=short_id, status=run.status
                    )
                )
            exists = s.scalar(
                select(WorkflowTask.id).where(
                    WorkflowTask.run_id == run.id,
                    WorkflowTask.step_id == step_id,
                    WorkflowTask.item_key == item_key,
                )
            )
            if exists is not None:
                raise InputError(
                    _("{short_id}: görev zaten var: {step_id}[{item_key}]").format(
                        short_id=short_id, step_id=step_id, item_key=item_key
                    )
                )
            now = utcnow()
            s.add(
                WorkflowTask(
                    run_id=run.id,
                    step_id=step_id,
                    item_key=item_key,
                    status=TaskState.PENDING.value,
                    attempts=0,
                    reason="",
                    item=dict(item) if item is not None else None,
                    created_at=now,
                    updated_at=now,
                )
            )
            run.updated_at = now
            self._mirror(s, run)
            return self._view(run)

        return self.db.write(fn)

    def transition_task(
        self,
        short_id: str,
        step_id: str,
        new: TaskState,
        *,
        item_key: str = "",
        reason: str = "",
        scan_short_id: str | None = None,
    ) -> RunView:
        def fn(s: Session) -> tuple[RunView, TaskView, str]:
            run = self._run(s, short_id)
            task = self._task(s, run, step_id, item_key)
            old = TaskState(task.status)
            check_task(old, new)
            now = utcnow()
            if new is TaskState.RUNNING:
                # Her RUNNING girişi bir denemedir (ilk çalışma veya FAILED/TIMEOUT → yeniden)
                task.attempts += 1
                if task.started_at is None:
                    task.started_at = now
            if scan_short_id is not None:
                task.scan_short_id = scan_short_id
            task.status = new.value
            task.reason = reason
            task.updated_at = now
            task.finished_at = now if is_terminal_task(new) else None
            run.updated_at = now
            self._mirror(s, run)
            return (
                self._view(run),
                TaskView(step_id, item_key, new, task.attempts, task.scan_short_id, reason),
                old.value,
            )

        view, task, old = self.db.write(fn)
        self.audit.write(
            "workflow.task_state",
            run=short_id,
            step=step_id,
            item=item_key,
            new=task.status.value,
            attempt=task.attempts,
            scan=task.scan_short_id,
            reason=reason,
        )
        data = {
            "run": short_id,
            "step": step_id,
            "item": item_key,
            "old": old,
            "new": task.status.value,
            "attempt": task.attempts,
            "scan": task.scan_short_id,
            "reason": reason,
        }
        self.bus.emit(
            WORKFLOW_TASK_STATE_CHANGED,
            workspace=self.layout.name,
            correlation_id=short_id,
            data=data,
        )
        if new is TaskState.AWAITING_APPROVAL:
            self.bus.emit(
                APPROVAL_REQUESTED,
                workspace=self.layout.name,
                correlation_id=short_id,
                data={
                    "source": "workflow",
                    "run": short_id,
                    "step": step_id,
                    "item": item_key,
                    "reason": reason,
                },
            )
        return view

    def update_task(
        self,
        short_id: str,
        step_id: str,
        item_key: str = "",
        **fields: Any,
    ) -> RunView:
        """Durum dışı görev verileri: ``output``, ``preview``, ``approved_via``, ``pgid``,
        ``scan_short_id``.
        Durum yalnızca ``transition_task`` ile değişir."""
        allowed = {"output", "preview", "approved_via", "pgid", "scan_short_id"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(_("güncellenemez alan: {v0}").format(v0=", ".join(sorted(unknown))))

        def fn(s: Session) -> RunView:
            run = self._run(s, short_id)
            task = self._task(s, run, step_id, item_key)
            for key, value in fields.items():
                setattr(task, key, dict(value) if isinstance(value, Mapping) else value)
            task.updated_at = utcnow()
            self._mirror(s, run)
            return self._view(run)

        return self.db.write(fn)

    def mark_interrupted(
        self, short_id: str, reason: str = "süreç beklenmedik biçimde sona erdi"
    ) -> RunView:
        """Çökme sonrası: RUNNING görevler INTERRUPTED (yarım tarama güvenilmez), çalışma
        INTERRUPTED. Tamamlanmış görevlere dokunulmaz (spec 11.7)."""

        def fn(s: Session) -> RunView:
            run = self._run(s, short_id)
            check_run(RunState(run.status), RunState.INTERRUPTED)
            now = utcnow()
            for t in run.tasks:
                if t.status == TaskState.RUNNING.value:
                    check_task(TaskState.RUNNING, TaskState.INTERRUPTED)
                    t.status = TaskState.INTERRUPTED.value
                    t.reason = reason
                    t.updated_at = now
            run.status = RunState.INTERRUPTED.value
            run.reason = reason
            run.updated_at = now
            self._mirror(s, run)
            return self._view(run)

        view = self.db.write(fn)
        self.audit.write("workflow.run_interrupted", run=short_id, reason=reason)
        return view

    def rewrite_mirror(self, short_id: str) -> None:
        """state.json'u veritabanından yeniden üretir (ayna yazılamamışsa)."""
        self.db.write(lambda s: self._mirror(s, self._run(s, short_id)))

    def read_mirror(self, short_id: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(
            (self.layout.run_dir(short_id) / STATE_NAME).read_text(encoding="utf-8")
        )
        return data

    def state_doc(self, short_id: str) -> dict[str, Any]:
        """Veritabanından üretilen belge (aynayla karşılaştırma için)."""
        with self.db.session() as s:
            doc: dict[str, Any] = json.loads(
                json.dumps(self._state_doc(self._run(s, short_id)), ensure_ascii=False)
            )
            return doc
