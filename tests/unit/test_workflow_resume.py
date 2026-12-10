"""Devam ettirme (spec 11.7, Faz 4 DoD 3) ve rastgele DAG'larda zamanlayıcı (Hypothesis).

Tüm araçlar sahtedir; hedefler 192.0.2.0/24 (belgelendirme aralığı) ve hiçbir paket gönderilmez.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from orbis.core.application import Application
from orbis.core.exceptions import OrbisError
from orbis.core.models.enums import TestType
from orbis.core.services.workflow_executor import SilentUI
from orbis.scope.rules import RuleAction
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState

T = TaskState


@pytest.fixture
def lab(app: Application, fake_nmap_path: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    return app


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    return True


def test_resume_after_sigkill(lab: Application, fake_nmap_path: Path, tmp_path: Path) -> None:
    """Workflow süreci SIGKILL ile öldürülür; resume tamamlanan görevi tekrarlamaz, yarım kalanı
    INTERRUPTED yapar, yetim araç sürecini (ve çocuğunu) sonlandırır, onaydan sonra tamamlar."""
    child_file = tmp_path / "child.pid"
    (fake_nmap_path / "nmap-sleep-192.0.2.11").write_text("60")
    (fake_nmap_path / "nmap-fork-192.0.2.11").write_text(str(child_file))
    wf = tmp_path / "wf.yaml"
    wf.write_text(
        yaml.safe_dump(
            {
                "id": "resume",
                "name": "resume",
                "version": 1,
                "steps": [
                    {"id": "a", "uses": "nmap", "with": {"targets": "192.0.2.10"}},
                    {"id": "b", "uses": "nmap", "needs": ["a"], "with": {"targets": "192.0.2.11"}},
                ],
            }
        )
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "orbis", "workflow", "run", str(wf), "--yes", "--non-interactive"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    store = lab.workflow_runs
    deadline = time.monotonic() + 30
    pgid = None
    while time.monotonic() < deadline:
        runs = store.list()
        if (
            runs
            and any(t.step_id == "b" and t.pgid for t in runs[-1].tasks)
            and child_file.exists()
        ):
            pgid = runs[-1].task("b").pgid
            break
        time.sleep(0.1)
    assert pgid is not None, "b görevi başlamadı"
    run_id = store.list()[-1].short_id
    child = int(child_file.read_text())
    os.kill(proc.pid, signal.SIGKILL)  # orbis çöktü
    proc.wait(timeout=10)
    assert _group_alive(pgid) and _alive(child)  # araç yetim kaldı (kendi oturumunda)

    (fake_nmap_path / "nmap-sleep-192.0.2.11").unlink()
    ex = lab.workflow_executor(SilentUI())
    run = asyncio.run(ex.execute(run_id))
    assert not _group_alive(pgid) and not _alive(child)  # yetim süreç grubu sonlandırıldı
    assert run.status is RunState.PAUSED
    assert run.task("a").status is T.COMPLETED and run.task("a").attempts == 1
    assert run.task("b").status is T.AWAITING_APPROVAL  # yarım kalan onaysız çalışmaz
    assert "yarım kaldı" in run.task("b").reason

    ex.approve(run_id, "b")
    run = asyncio.run(ex.execute(run_id))
    assert run.status is RunState.COMPLETED
    assert run.task("b").status is T.COMPLETED and run.task("b").attempts == 2
    a_scans = [s for s in lab.inventory.history(100) if "192.0.2.10" in (s.targets or [])]
    assert len(a_scans) == 1  # tamamlanan görev tekrar çalışmadı
    events = [e["event"] for e in lab.audit.read()]
    assert "workflow.run_interrupted" in events and "workflow.orphan_killed" in events
    _only_fake_tools(lab)


def test_resume_of_finished_run_is_refused(lab: Application, tmp_path: Path) -> None:
    wf = tmp_path / "wf.yaml"
    wf.write_text(
        yaml.safe_dump(
            {
                "id": "x",
                "name": "x",
                "version": 1,
                "steps": [{"id": "a", "uses": "nmap", "with": {"targets": "192.0.2.10"}}],
            }
        )
    )
    ex = lab.workflow_executor(SilentUI())
    run = asyncio.run(ex.start(load_workflow(wf), wf, {}))
    assert run.status is RunState.COMPLETED
    with pytest.raises(OrbisError, match="bitmiş"):
        asyncio.run(ex.execute(run.short_id))


# ------------------------------------------------------------------ rastgele DAG


@st.composite
def dags(draw: st.DrawFn) -> list[dict[str, Any]]:
    n = draw(st.integers(min_value=1, max_value=7))
    steps = []
    for i in range(n):
        needs = draw(st.lists(st.integers(0, i - 1), unique=True, max_size=3)) if i else []
        steps.append(
            {
                "id": f"s{i}",
                "uses": "builtin/report",
                "needs": [f"s{j}" for j in sorted(needs)],
                "on_failure": draw(st.sampled_from(["stop", "continue"])),
                "fail": draw(st.booleans()),
            }
        )
    return steps


@settings(
    max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(dags())
def test_scheduler_respects_dependencies_on_random_dags(
    lab: Application, tmp_path: Path, steps: list[dict[str, Any]]
) -> None:
    fails = {s["id"] for s in steps if s.pop("fail")}
    path = tmp_path / f"dag-{len(lab.workflow_runs.list())}.yaml"
    path.write_text(yaml.safe_dump({"id": "dag", "name": "dag", "version": 1, "steps": steps}))
    wf = load_workflow(path)
    ex = lab.workflow_executor(SilentUI())
    order: list[str] = []

    def fake_report(live: Any, step: Any) -> dict[str, Any]:
        view = ex.store.get(live.run)
        for need in step.needs:  # her bağımlılık bu adım başlamadan sonuçlanmış olmalı
            assert need in order, f"{step.id} {need}'den önce başladı"
            assert all(t.status in (T.COMPLETED, T.FAILED) for t in view.tasks if t.step_id == need)
        order.append(step.id)
        if step.id in fails:
            raise OrbisError("enjekte hata")
        return {"results": 1}

    ex._report = fake_report  # type: ignore[method-assign]
    run = asyncio.run(ex.start(wf, path, {}))

    final = {t.step_id: t.status for t in run.tasks}
    assert run.status in (RunState.COMPLETED, RunState.FAILED)  # takılı kalmaz
    assert set(final) == {s["id"] for s in steps}
    on_failure = {s["id"]: s["on_failure"] for s in steps}
    needs = {s["id"]: s["needs"] for s in steps}
    for sid, status in final.items():
        dead = [
            n
            for n in needs[sid]
            if final[n] is T.BLOCKED or (final[n] is T.FAILED and on_failure[n] == "stop")
        ]
        if dead:
            assert status is T.BLOCKED, (sid, dead)
        else:
            assert status is (T.FAILED if sid in fails else T.COMPLETED), (sid, status)
    assert (run.status is RunState.COMPLETED) == all(s is T.COMPLETED for s in final.values())


def _start_slow_run(
    fake_nmap_path: Path, tmp_path: Path, lab: Application
) -> tuple[Any, str, int, int]:
    child_file = tmp_path / "child.pid"
    (fake_nmap_path / "nmap-sleep").write_text("60")
    (fake_nmap_path / "nmap-fork").write_text(str(child_file))
    wf = tmp_path / "slow.yaml"
    wf.write_text(
        yaml.safe_dump(
            {
                "id": "slow",
                "name": "slow",
                "version": 1,
                "steps": [{"id": "a", "uses": "nmap", "with": {"targets": "192.0.2.10"}}],
            }
        )
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "orbis", "workflow", "run", str(wf), "--yes", "--non-interactive"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        runs = lab.workflow_runs.list()
        if runs and runs[-1].tasks and runs[-1].task("a").pgid and child_file.exists():
            break
        time.sleep(0.1)
    run = lab.workflow_runs.list()[-1]
    pgid = run.task("a").pgid
    assert pgid is not None
    return proc, run.short_id, pgid, int(child_file.read_text())


def _only_fake_tools(lab: Application) -> None:
    """Kural güvencesi: alt süreçteki orbis de sahte nmap'i (7.95) kullandı, gerçeğini değil."""
    versions = {s.tool_version for s in lab.inventory.history(500)}
    assert versions <= {"7.95", None}, versions


def test_ctrl_c_cancels_run_and_kills_process_groups(
    lab: Application, fake_nmap_path: Path, tmp_path: Path
) -> None:
    proc, run_id, pgid, child = _start_slow_run(fake_nmap_path, tmp_path, lab)
    proc.send_signal(signal.SIGINT)  # Ctrl+C
    assert proc.wait(timeout=30) == 4  # spec 6.3: kullanıcı iptali
    run = lab.workflow_runs.get(run_id)
    assert run.status is RunState.CANCELLED and run.task("a").status is T.CANCELLED
    assert not _group_alive(pgid) and not _alive(child)
    _only_fake_tools(lab)


def test_cancel_from_another_process(
    lab: Application, fake_nmap_path: Path, tmp_path: Path
) -> None:
    proc, run_id, pgid, child = _start_slow_run(fake_nmap_path, tmp_path, lab)
    assert lab.workflow_executor().cancel(run_id) == "signalled"  # SIGTERM → aynı iptal yolu
    proc.wait(timeout=30)
    run = lab.workflow_runs.get(run_id)
    assert run.status is RunState.CANCELLED
    assert not _group_alive(pgid) and not _alive(child)
    _only_fake_tools(lab)
