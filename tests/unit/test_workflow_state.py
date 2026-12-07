"""Workflow çalışma/görev durum makineleri ve kalıcılık (spec 11.6, 11.7; Faz 4 dal 3)."""

from __future__ import annotations

import os
from collections import deque
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from orbis.core.application import Application
from orbis.core.exceptions import InputError, PathTraversalError
from orbis.core.services.workflow_runs import (
    SNAPSHOT_NAME,
    STATE_NAME,
    SnapshotMismatchError,
)
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import (
    RUN_TRANSITIONS,
    TASK_TRANSITIONS,
    InvalidTransitionError,
    RunState,
    TaskState,
    check_run,
    check_task,
    is_terminal_task,
)

EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"
T = TaskState

# ------------------------------------------------------------------ saf durum makinesi


def test_task_table_is_complete_and_terminals_are_exact() -> None:
    assert set(TASK_TRANSITIONS) == set(TaskState)
    assert {s for s in TaskState if is_terminal_task(s)} == {
        T.COMPLETED,
        T.CANCELLED,
        T.DECLINED,
        T.SKIPPED,
        T.BLOCKED,
        T.REJECTED,
    }
    for targets in TASK_TRANSITIONS.values():
        assert targets <= set(TaskState)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (T.INTERRUPTED, T.RUNNING),  # yarım tarama yalnızca onayla yeniden çalışır
        (T.REJECTED, T.RUNNING),  # kapsam reddi asla yeniden denenmez
        (T.DECLINED, T.RUNNING),
        (T.COMPLETED, T.RUNNING),
        (T.PENDING, T.RUNNING),  # bağımlılık beklemeden çalışmaz
        (T.BLOCKED, T.SKIPPED),
    ],
)
def test_forbidden_task_edges(old: TaskState, new: TaskState) -> None:
    with pytest.raises(InvalidTransitionError) as e:
        check_task(old, new)
    assert e.value.code == "E7018"


def _reachable(table: dict, start: object) -> set:  # type: ignore[type-arg]
    seen, queue = {start}, deque([start])
    while queue:
        for nxt in table[queue.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def test_every_state_reachable_and_can_finish() -> None:
    assert _reachable(TASK_TRANSITIONS, T.PENDING) == set(TaskState)
    assert _reachable(RUN_TRANSITIONS, RunState.PENDING) == set(RunState)
    for s in TaskState:  # her durumdan bir son duruma varılabilir (takılı kalma yok)
        assert any(is_terminal_task(x) for x in _reachable(TASK_TRANSITIONS, s))
    for r in RunState:
        assert any(not RUN_TRANSITIONS[x] for x in _reachable(RUN_TRANSITIONS, r))


@given(st.lists(st.sampled_from(list(TaskState)), max_size=40))
def test_random_task_sequences_never_leave_the_machine(attempts: list[TaskState]) -> None:
    state = T.PENDING
    for target in attempts:
        try:
            check_task(state, target)
        except InvalidTransitionError:
            assert target not in TASK_TRANSITIONS[state]
            continue
        was_terminal = is_terminal_task(state)
        state = target
        assert not was_terminal  # son durumdan hiçbir geçiş kabul edilmez
        assert state in TASK_TRANSITIONS


@given(st.lists(st.sampled_from(list(RunState)), max_size=30))
def test_random_run_sequences_never_leave_the_machine(attempts: list[RunState]) -> None:
    state = RunState.PENDING
    for target in attempts:
        try:
            check_run(state, target)
        except InvalidTransitionError:
            continue
        assert RUN_TRANSITIONS[state]  # son durumdan çıkış yok
        state = target


# ------------------------------------------------------------------ kalıcılık


@pytest.fixture
def source(tmp_path: Path) -> Path:
    p = tmp_path / "wrb.yaml"
    p.write_bytes(EK_D.read_bytes())
    return p


def consistent(app: Application, run: str) -> None:
    assert app.workflow_runs.read_mirror(run) == app.workflow_runs.state_doc(run)


def test_create_run_snapshots_the_file(app: Application, source: Path) -> None:
    store = app.workflow_runs
    wf = load_workflow(source)
    run = store.create_run(wf, source, {"target": "192.0.2.10"})
    assert run.short_id == "R-0001" and run.status is RunState.PENDING
    run_dir = app.layout.run_dir("R-0001")
    assert (run_dir / SNAPSHOT_NAME).read_bytes() == source.read_bytes()
    consistent(app, "R-0001")
    doc = store.read_mirror("R-0001")
    assert doc["schema"] == 1 and doc["run"]["inputs"] == {"target": "192.0.2.10"}
    assert doc["run"]["workflow"]["sha256"] == run.workflow_sha256

    # Kaynak dosya sonradan değişse de çalışma kendi kopyasını kullanır
    source.write_text(source.read_text().replace("Temel web keşfi", "Değiştirildi"))
    assert store.load_snapshot("R-0001") == wf
    assert store.create_run(load_workflow(source), source).short_id == "R-0002"
    events = [e["event"] for e in app.audit.read()]
    assert events.count("workflow.run_created") == 2


def test_tampered_snapshot_and_changed_source_rejected(app: Application, source: Path) -> None:
    store = app.workflow_runs
    wf = load_workflow(source)
    store.create_run(wf, source)
    snap = app.layout.run_dir("R-0001") / SNAPSHOT_NAME
    snap.write_text(snap.read_text().replace("profile: standard", "profile: deep", 1))
    with pytest.raises(SnapshotMismatchError):
        store.load_snapshot("R-0001")
    # Doğrulamadan sonra dosya değişirse çalışma hiç başlatılmaz
    source.write_text(source.read_text().replace("version: 1", "version: 2", 1))
    with pytest.raises(SnapshotMismatchError):
        store.create_run(wf, source)
    assert [r.short_id for r in store.list()] == ["R-0001"]


def test_task_lifecycle_attempts_and_mirror(app: Application, source: Path) -> None:
    store = app.workflow_runs
    store.create_run(load_workflow(source), source)
    store.transition_run("R-0001", RunState.RUNNING)
    store.add_task("R-0001", "services")
    store.add_task("R-0001", "dirs", item_key="http://192.0.2.10/")
    with pytest.raises(InputError, match="zaten var"):
        store.add_task("R-0001", "services")

    steps = [
        ("services", "", T.WAITING_DEPS, None),
        ("services", "", T.RUNNING, "0001"),
        ("services", "", T.COMPLETED, None),
        ("dirs", "http://192.0.2.10/", T.WAITING_DEPS, None),
        ("dirs", "http://192.0.2.10/", T.AWAITING_APPROVAL, None),
        ("dirs", "http://192.0.2.10/", T.RUNNING, "0002"),
        ("dirs", "http://192.0.2.10/", T.TIMEOUT, None),
        ("dirs", "http://192.0.2.10/", T.RUNNING, "0003"),  # yeniden deneme
        ("dirs", "http://192.0.2.10/", T.COMPLETED, None),
    ]
    for step, item, state, scan in steps:
        store.transition_task("R-0001", step, state, item_key=item, scan_short_id=scan)
        consistent(app, "R-0001")  # her geçişten sonra ayna = veritabanı

    run = store.get("R-0001")
    assert run.task("services").attempts == 1 and run.task("services").scan_short_id == "0001"
    dirs = run.task("dirs", "http://192.0.2.10/")
    assert dirs.attempts == 2 and dirs.scan_short_id == "0003" and dirs.status is T.COMPLETED
    doc = store.read_mirror("R-0001")
    assert all(t["finished_at"] for t in doc["tasks"])

    store.transition_run("R-0001", RunState.COMPLETED)
    assert store.read_mirror("R-0001")["run"]["finished_at"] is not None
    with pytest.raises(InputError, match="bitmiş"):
        store.add_task("R-0001", "report")
    states = [e["new"] for e in app.audit.read() if e["event"] == "workflow.task_state"]
    assert states[-1] == "COMPLETED" and len(states) == len(steps)


def test_invalid_transition_changes_nothing(app: Application, source: Path) -> None:
    store = app.workflow_runs
    store.create_run(load_workflow(source), source)
    store.add_task("R-0001", "services")
    before = store.read_mirror("R-0001")
    with pytest.raises(InvalidTransitionError):
        store.transition_task("R-0001", "services", T.RUNNING)  # PENDING → RUNNING yok
    with pytest.raises(InvalidTransitionError):
        store.transition_run("R-0001", RunState.COMPLETED)  # PENDING → COMPLETED yok
    assert store.read_mirror("R-0001") == before
    consistent(app, "R-0001")
    with pytest.raises(InputError):
        store.transition_task("R-0001", "ghost", T.WAITING_DEPS)
    with pytest.raises(InputError):
        store.get("R-0099")


def test_mark_interrupted_keeps_completed_tasks(app: Application, source: Path) -> None:
    store = app.workflow_runs
    store.create_run(load_workflow(source), source)
    store.transition_run("R-0001", RunState.RUNNING)
    for step in ("services", "tech"):
        store.add_task("R-0001", step)
        store.transition_task("R-0001", step, T.WAITING_DEPS)
        store.transition_task("R-0001", step, T.RUNNING)
    store.transition_task("R-0001", "services", T.COMPLETED)

    run = store.mark_interrupted("R-0001")
    assert run.status is RunState.INTERRUPTED
    assert run.task("services").status is T.COMPLETED
    assert run.task("tech").status is T.INTERRUPTED
    consistent(app, "R-0001")
    # Devam: çalışma yeniden RUNNING; yarım görev önce onaya döner, sonra yeni deneme
    store.transition_run("R-0001", RunState.RUNNING)
    store.transition_task("R-0001", "tech", T.AWAITING_APPROVAL)
    run = store.transition_task("R-0001", "tech", T.RUNNING)
    assert run.task("tech").attempts == 2
    assert run.task("services").attempts == 1  # tamamlanan görev tekrar çalışmadı


def test_mirror_write_failure_rolls_back(
    app: Application, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """state.json asla yarım yazılmaz; yazılamazsa geçiş de veritabanına işlenmez."""
    store = app.workflow_runs
    store.create_run(load_workflow(source), source)
    store.add_task("R-0001", "services")
    before = store.read_mirror("R-0001")
    real_replace = os.replace

    def boom(src: object, dst: object) -> None:
        raise OSError("disk dolu")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk dolu"):
        store.transition_task("R-0001", "services", T.WAITING_DEPS)
    monkeypatch.setattr(os, "replace", real_replace)

    assert store.get("R-0001").task("services").status is T.PENDING
    assert store.read_mirror("R-0001") == before
    run_dir = app.layout.run_dir("R-0001")
    assert sorted(p.name for p in run_dir.iterdir()) == [STATE_NAME, SNAPSHOT_NAME]
    # Ayna veritabanından yeniden üretilebilir
    (run_dir / STATE_NAME).write_text("{}")
    store.rewrite_mirror("R-0001")
    consistent(app, "R-0001")


@pytest.mark.parametrize("bad", ["../x", "R-1", "0001", "R-0001/../../etc", ""])
def test_run_dir_rejects_traversal(app: Application, bad: str) -> None:
    with pytest.raises(PathTraversalError):
        app.layout.run_dir(bad)
