"""Workflow yürütücüsü: bileşen testleri (sahte araçlar; ağ yok, tüm hedefler 192.0.2.0/24 ve
sahte araçlara gider — gerçek bir araç çalışmaz).

Spec 11.2–11.8; Faz 4 bitti tanımı 1 ve 4.
"""

from __future__ import annotations

import asyncio
import os
import signal
from pathlib import Path
from typing import Any

import pytest
import yaml

from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.core.services.workflow_executor import SilentUI, TaskPreview
from orbis.scope.rules import RuleAction
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState

EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"
T = TaskState


@pytest.fixture
def lab(app: Application, fake_web_tools: Path, wordlist: Path) -> Application:
    """Sahte araçlar: nmap gerçek lab çıktısını (192.0.2.10: 12222 ssh, 18080 http) döndürür."""
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    for profile in ("fast", "standard", "deep"):
        app.config.set(f"wordlists.web.{profile}", str(wordlist))
    return app


def ek_d(tmp_path: Path) -> Path:
    p = tmp_path / "web-recon-basic.yaml"
    p.write_text(EK_D.read_text().replace('min_platform: "0.4.0"', 'min_platform: "0.3.0"'))
    return p


def write_wf(tmp_path: Path, steps: list[dict[str, Any]], **extra: Any) -> Path:
    data = {"id": "t", "name": "test", "version": 1, "steps": steps, **extra}
    p = tmp_path / f"wf-{len(list(tmp_path.glob('wf-*.yaml')))}.yaml"
    p.write_text(yaml.safe_dump(data))
    return p


def nmap(step_id: str, target: str, **extra: Any) -> dict[str, Any]:
    return {"id": step_id, "uses": "nmap", "with": {"targets": target}, **extra}


async def run_wf(
    app: Application, path: Path, inputs: dict[str, str] | None = None, ui: Any = None
):  # type: ignore[no-untyped-def]
    ex = app.workflow_executor(ui or SilentUI())
    return ex, await ex.start(load_workflow(path), path, inputs or {})


def states(run: Any) -> dict[str, TaskState]:
    return {t.label: t.status for t in run.tasks}


def timeline(path: Path) -> list[tuple[str, str, float]]:
    rows = []
    for line in path.read_text().splitlines():
        kind, target, ts, _pid = line.split()
        rows.append((kind, target, float(ts)))
    return rows


def max_overlap(events: list[tuple[str, str, float]]) -> int:
    level = peak = 0
    for kind, _t, _ts in sorted(events, key=lambda e: (e[2], e[0] == "start")):
        level += 1 if kind == "start" else -1
        peak = max(peak, level)
    return peak


def scans_for(app: Application, target: str) -> list[str]:
    return [s.short_id for s in app.inventory.history(500) if target in (s.targets or [])]


# ------------------------------------------------------------------ Ek D akışı


async def test_ek_d_pauses_for_approval_then_completes(lab: Application, tmp_path: Path) -> None:
    src = ek_d(tmp_path)
    ex, run = await run_wf(lab, src, {"target": "192.0.2.10"})
    assert run.status is RunState.PAUSED, [(t.label, t.status, t.reason) for t in run.tasks]
    st = states(run)
    assert st["services"] is T.COMPLETED and st["http_services"] is T.COMPLETED
    assert st["tech[192.0.2.10:tcp/18080]"] is T.COMPLETED
    assert st["dirs[192.0.2.10:tcp/18080]"] is T.AWAITING_APPROVAL
    assert st["report"] is T.WAITING_DEPS
    # Onay beklerken FFUF hiç başlatılmadı; önizlemesi ve kapsam kararı kaydedildi
    dirs = run.task("dirs", "192.0.2.10:tcp/18080")
    assert dirs.scan_short_id is None and dirs.attempts == 0
    assert dirs.preview and dirs.preview["argv"][0] == "ffuf"
    argv = dirs.preview["argv"]
    assert argv[argv.index("-u") + 1] == "http://192.0.2.10:18080/FUZZ"  # tek FUZZ (Ek D)
    assert " ".join(argv).count("FUZZ") == 1
    assert any(d[1] for d in dirs.preview["decisions"])
    previews = [e for e in lab.audit.read() if e["event"] == "workflow.preview"]
    assert {e["task"] for e in previews} >= {"services", "tech[192.0.2.10:tcp/18080]"}

    ex.approve(run.short_id, "dirs", all_items=True)
    run = await ex.execute(run.short_id)
    assert run.status is RunState.COMPLETED, [(t.label, t.status, t.reason) for t in run.tasks]
    report = run.task("report").output or {}
    text = (lab.layout.root / str(report["report"])).read_text()
    assert "http://192.0.2.10:18080/admin" in text  # ffuf sonucu tek ağaçta, raporda
    view = lab.inventory.show("192.0.2.10")
    http = next(s for s in view.services if s.port == 18080)
    assert {src.tool_id for src in view.service_sources[http.id]} >= {"nmap", "whatweb", "ffuf"}


async def test_argv_matches_cli_preview(lab: Application, tmp_path: Path) -> None:
    """Workflow'dan çalıştırılan komut, aynı girdiyle CLI önizlemesiyle birebir aynı."""
    from orbis.adapters.base import ScanRequest

    src = write_wf(tmp_path, [nmap("a", "192.0.2.10", timeout=600)])
    _, run = await run_wf(lab, src)
    scan_id = run.task("a").scan_short_id
    executed = (lab.layout.scan_dir(scan_id or "") / "command.json").read_text()
    cli = await lab.scans.prepare(
        "nmap", ScanRequest(targets=("192.0.2.10",), options={"timeout": 600}), dry_run=True
    )
    import json
    import re

    norm = lambda argv: [re.sub(r"/scans/\d{4,}", "/scans/<id>", a) for a in argv]  # noqa: E731
    assert norm(json.loads(executed)["argv"]) == norm(list(cli.spec.argv))


async def test_for_each_only_in_scope_items(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    """Sahte nmap 192.0.2.10 VE 192.0.2.11'i raporlar; kapsam yalnızca .10 → .11 aday kalır ve
    hiçbir görevin girdisi olmaz."""
    lab.scope.remove_rule("r1")
    lab.scope.add_rule(
        lab.scope.build_rule(
            "192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    (fake_web_tools / "nmap-fixture").write_text("synthetic/nmap/7.95/basic_services.xml")
    src = write_wf(
        tmp_path,
        [
            nmap("svc", "192.0.2.10"),
            {
                "id": "web",
                "uses": "builtin/select",
                "needs": ["svc"],
                "with": {"from": "svc", "where": {"name": {"in": ["http", "http-proxy"]}}},
            },
            {
                "id": "tech",
                "uses": "whatweb",
                "needs": ["web"],
                "for_each": "web",
                "with": {"url": "${item.url}"},
            },
        ],
    )
    _, run = await run_wf(lab, src)
    items = {t.item_key for t in run.tasks if t.step_id == "tech"}
    assert items == {"192.0.2.10:tcp/80"}  # 8080 fixture'da filtered: servis değil
    assert not any("192.0.2.11" in t.label for t in run.tasks)
    assert scans_for(lab, "http://192.0.2.11:443/") == [] and scans_for(lab, "192.0.2.11") == []
    host11 = lab.inventory.show("192.0.2.11").host
    assert host11.scope_status == "candidate"


async def test_no_items_skips_for_each_and_report_still_runs(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-fixture").write_text("nmap/7.993/no_open_ports.xml")
    src = ek_d(tmp_path)
    _, run = await run_wf(lab, src, {"target": "192.0.2.20"})
    assert run.status is RunState.COMPLETED, [(t.label, t.status) for t in run.tasks]
    assert {t.step_id for t in run.tasks} == {"services", "http_services", "report"}
    assert run.task("http_services").output == {
        **(run.task("http_services").output or {}),
        "count": 0,
    }


# ------------------------------------------------------------------ hata politikası


async def test_rejected_never_retried_and_stop_blocks_dependents(
    lab: Application, tmp_path: Path
) -> None:
    src = write_wf(
        tmp_path,
        [
            nmap(
                "out",
                "203.0.113.9",  # kapsam dışı
                on_failure="stop",
                retry={"max_attempts": 3, "on": ["TIMEOUT"], "backoff_seconds": 0},
            ),
            nmap("after", "192.0.2.10", needs=["out"]),
            nmap("other", "192.0.2.11"),
        ],
    )
    _, run = await run_wf(lab, src)
    st = states(run)
    assert st["out"] is T.REJECTED and run.task("out").attempts == 0
    assert st["after"] is T.BLOCKED
    assert st["other"] is T.COMPLETED  # bağımsız dal sürer
    assert run.status is RunState.FAILED
    assert scans_for(lab, "203.0.113.9") == []  # hiçbir süreç, hiçbir tarama kaydı


async def test_continue_lets_dependents_run(lab: Application, tmp_path: Path) -> None:
    src = write_wf(
        tmp_path,
        [
            nmap("out", "203.0.113.9", on_failure="continue"),
            nmap("after", "192.0.2.10", needs=["out"]),
        ],
    )
    _, run = await run_wf(lab, src)
    assert states(run) == {"out": T.REJECTED, "after": T.COMPLETED}


@pytest.mark.parametrize("value", ["-oX /tmp/pwn", "192.0.2.10;id", "$(id)"])
async def test_injected_input_never_reaches_a_process(
    lab: Application, tmp_path: Path, value: str
) -> None:
    src = write_wf(
        tmp_path,
        [{"id": "a", "uses": "nmap", "with": {"targets": "${inputs.t}"}}],
        inputs={"t": {"type": "network_target", "required": True}},
    )
    _, run = await run_wf(lab, src, {"t": value})
    assert run.task("a").status is T.REJECTED and run.task("a").scan_short_id is None
    assert lab.inventory.history(50) == []


async def test_timeout_retried_with_exponential_backoff(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-sleep").write_text("30")
    src = write_wf(
        tmp_path,
        [
            nmap(
                "slow",
                "192.0.2.10",
                timeout=1,
                retry={"max_attempts": 3, "on": ["TIMEOUT"], "backoff_seconds": 5},
            )
        ],
    )
    ex = lab.workflow_executor(SilentUI())
    delays: list[float] = []

    async def fake_sleep(s: float) -> None:
        delays.append(s)

    ex.sleep = fake_sleep
    run = await ex.start(load_workflow(src), src, {})
    task = run.task("slow")
    assert task.status is T.TIMEOUT and task.attempts == 3
    assert delays == [5, 10]  # üstel bekleme
    assert len(scans_for(lab, "192.0.2.10")) == 3  # her deneme ayrı tarama, kanıt korunur
    assert run.status is RunState.FAILED


# ------------------------------------------------------------------ onay


async def test_interactive_approve_all_still_previews_each_item(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-fixture").write_text("synthetic/nmap/7.95/basic_services.xml")
    src = write_wf(
        tmp_path,
        [
            nmap("svc", "192.0.2.10"),
            {
                "id": "web",
                "uses": "builtin/select",
                "needs": ["svc"],
                "with": {"from": "svc", "where": {"name": {"in": ["http", "http-proxy"]}}},
            },
            {
                "id": "dirs",
                "uses": "ffuf",
                "needs": ["web"],
                "for_each": "web",
                "approval": "required",
                "with": {"url": "${item.url}"},
            },
        ],
    )
    asked: list[TaskPreview] = []

    class UI(SilentUI):
        interactive = True

        def ask_approval(self, preview: TaskPreview) -> Any:
            asked.append(preview)
            return "all"

    _, run = await run_wf(lab, src, ui=UI())
    assert run.status is RunState.COMPLETED
    assert len(asked) == 1  # yalnızca ilk öğe soruldu
    dirs = [t for t in run.tasks if t.step_id == "dirs"]
    assert len(dirs) == 2 and all(t.preview and t.preview["decisions"] for t in dirs)
    previews = [e for e in lab.audit.read() if e["event"] == "workflow.preview"]
    assert sum(1 for e in previews if e["task"].startswith("dirs[")) == 2


async def test_decline_is_final(lab: Application, tmp_path: Path) -> None:
    src = ek_d(tmp_path)
    ex, run = await run_wf(lab, src, {"target": "192.0.2.10"})
    ex.decline(run.short_id, "dirs", all_items=True)
    run = await ex.execute(run.short_id)
    assert run.task("dirs", "192.0.2.10:tcp/18080").status is T.DECLINED
    assert run.task("report").status is T.COMPLETED  # Ek D: on_failure continue
    assert run.status is RunState.FAILED


def test_intrusive_cannot_be_approved_in_bulk_or_weakly(lab: Application) -> None:
    from orbis.core.exceptions import OrbisError

    ex = lab.workflow_executor()
    store = lab.workflow_runs
    src = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"
    run = store.create_run(load_workflow(src), src)
    store.add_task(run.short_id, "dirs", "x")
    store.transition_task(run.short_id, "dirs", T.WAITING_DEPS, item_key="x")
    store.transition_task(run.short_id, "dirs", T.AWAITING_APPROVAL, item_key="x")
    store.update_task(run.short_id, "dirs", "x", preview={"argv": ["x"], "risk": "intrusive"})
    with pytest.raises(OrbisError, match="MÜDAHALECİ"):
        ex.approve(run.short_id, "dirs", all_items=True)
    with pytest.raises(OrbisError, match="MÜDAHALECİ"):
        ex.approve(run.short_id, "dirs[x]")
    assert len(ex.approve(run.short_id, "dirs[x]", strong=True)) == 1
    assert store.get(run.short_id).task("dirs", "x").approved_via == "interactive-strong"


# ------------------------------------------------------------------ eşzamanlılık


async def test_independent_branches_run_in_parallel(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    tl = tmp_path / "timeline.log"
    (fake_web_tools / "nmap-timeline").write_text(str(tl))
    (fake_web_tools / "nmap-sleep").write_text("0.6")
    src = write_wf(tmp_path, [nmap("a", "192.0.2.10"), nmap("b", "192.0.2.11")])
    _, run = await run_wf(lab, src)
    assert run.status is RunState.COMPLETED
    assert max_overlap(timeline(tl)) == 2


async def test_host_limit_one_active_scan_per_host(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    """Faz 4 DoD 4: aynı hosta dört görev; aynı anda en fazla biri çalışır."""
    tl = tmp_path / "timeline.log"
    (fake_web_tools / "nmap-timeline").write_text(str(tl))
    (fake_web_tools / "nmap-sleep").write_text("0.3")
    src = write_wf(tmp_path, [nmap(f"s{i}", "192.0.2.10") for i in range(4)])
    _, run = await run_wf(lab, src)
    assert run.status is RunState.COMPLETED
    events = timeline(tl)
    assert len(events) == 8 and max_overlap(events) == 1


async def test_global_limit_narrowed_by_workflow(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    tl = tmp_path / "timeline.log"
    (fake_web_tools / "nmap-timeline").write_text(str(tl))
    (fake_web_tools / "nmap-sleep").write_text("0.4")
    hosts = [f"192.0.2.{i}" for i in range(10, 15)]
    src = write_wf(
        tmp_path, [nmap(f"s{i}", h) for i, h in enumerate(hosts)], settings={"max_parallel": 2}
    )
    _, run = await run_wf(lab, src)
    assert run.status is RunState.COMPLETED
    assert max_overlap(timeline(tl)) == 2  # paralel ama sınır aşılmıyor


async def test_global_default_limit_is_three(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    tl = tmp_path / "timeline.log"
    (fake_web_tools / "nmap-timeline").write_text(str(tl))
    (fake_web_tools / "nmap-sleep").write_text("0.4")
    src = write_wf(tmp_path, [nmap(f"s{i}", f"192.0.2.{20 + i}") for i in range(6)])
    _, run = await run_wf(lab, src)
    assert run.status is RunState.COMPLETED and max_overlap(timeline(tl)) == 3


# ------------------------------------------------------------------ iptal


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def test_cancel_kills_running_tools_and_children(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    child_file = tmp_path / "child.pid"
    (fake_web_tools / "nmap-fork").write_text(str(child_file))
    (fake_web_tools / "nmap-sleep").write_text("30")
    src = write_wf(tmp_path, [nmap("a", "192.0.2.10"), nmap("b", "192.0.2.11", needs=["a"])])
    ex = lab.workflow_executor(SilentUI())
    job = asyncio.create_task(ex.start(load_workflow(src), src, {}))
    for _ in range(200):
        await asyncio.sleep(0.05)
        runs = lab.workflow_runs.list()
        if runs and runs[-1].tasks and runs[-1].task("a").pgid and child_file.exists():
            break
    run_id = lab.workflow_runs.list()[-1].short_id
    pgid = lab.workflow_runs.get(run_id).task("a").pgid
    child = int(child_file.read_text())
    assert pgid and _alive(pgid) and _alive(child)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    run = lab.workflow_runs.get(run_id)
    assert run.status is RunState.CANCELLED
    assert states(run) == {"a": T.CANCELLED, "b": T.CANCELLED}
    await asyncio.sleep(0.2)
    assert not _alive(pgid) and not _alive(child)  # alt süreç kalmadı


def test_cancel_command_on_paused_run(lab: Application, tmp_path: Path) -> None:
    src = ek_d(tmp_path)
    ex = lab.workflow_executor(SilentUI())
    run = asyncio.run(ex.start(load_workflow(src), src, {"target": "192.0.2.10"}))
    assert run.status is RunState.PAUSED
    assert ex.cancel(run.short_id) == "cancelled"
    run = lab.workflow_runs.get(run.short_id)
    assert run.status is RunState.CANCELLED
    assert run.task("dirs", "192.0.2.10:tcp/18080").status is T.CANCELLED
    assert run.task("services").status is T.COMPLETED


def test_run_lock_rejects_second_executor(lab: Application, tmp_path: Path) -> None:
    from orbis.workspace.locks import RunBusyError, RunLock, holder_pid

    src = ek_d(tmp_path)
    run = lab.workflow_runs.create_run(load_workflow(src), src, {"target": "192.0.2.10"})
    lock_path = lab.layout.run_dir(run.short_id) / "run.lock"
    with RunLock(lock_path):
        assert holder_pid(lock_path) == os.getpid()
        with pytest.raises(RunBusyError):
            asyncio.run(lab.workflow_executor().execute(run.short_id))
    assert holder_pid(lock_path) is None


def test_signal_constants_available() -> None:
    assert signal.SIGTERM and signal.SIGKILL


# ------------------------------------------------------------------ CLI


def test_cli_run_approve_status_cancel(lab: Application, tmp_path: Path) -> None:
    import json

    from typer.testing import CliRunner

    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    src = ek_d(tmp_path)
    bad = tmp_path / "t7.yaml"
    bad.write_text(src.read_text().replace('"${inputs.target}"', "\"${__import__('os')}\""))
    STATE._app, STATE.workspace = lab, "lab"
    runner = CliRunner()

    def run(*args: str) -> Any:
        return runner.invoke(cli, list(args), catch_exceptions=False)

    try:
        r = run(
            "workflow", "run", str(bad), "--yes", "--non-interactive", "-i", "target=192.0.2.10"
        )
        assert r.exit_code == 1 and "E7013" in r.output  # T7: hiçbir şey başlamadı
        assert lab.workflow_runs.list() == []
        r = run(
            "workflow", "run", str(src), "--yes", "--non-interactive", "-i", "target=203.0.113.9"
        )
        assert r.exit_code == 3 and lab.workflow_runs.list() == []  # kapsam dışı girdi
        from orbis.core.exceptions import InputError

        with pytest.raises(InputError, match="başlatma onayı"):  # başlatma onayı şart
            run("workflow", "run", str(src), "--non-interactive", "-i", "target=192.0.2.10")
        assert lab.workflow_runs.list() == []

        r = run(
            "workflow", "run", str(src), "--yes", "--non-interactive", "-i", "target=192.0.2.10"
        )
        assert r.exit_code == 6, r.output  # onay bekliyor (ExitCode.PENDING_APPROVAL)
        out = " ".join(r.output.split())
        assert "En yüksek risk: AKTİF" in out and "R-0001" in out and "AWAITING_APPROVAL" in out
        data = json.loads(run("--json", "workflow", "status", "R-0001").output)
        assert data["status"] == "PAUSED"
        r = run("workflow", "approve", "R-0001", "dirs", "--all", "--non-interactive")
        assert r.exit_code == 0, r.output
        assert (
            json.loads(run("--json", "workflow", "status", "R-0001").output)["status"]
            == "COMPLETED"
        )
        assert "R-0001" in run("workflow", "status").output
        # liste ve tekil görünüm "workflow" alanını aynı biçimde verir (kimlik@sürüm)
        listed = json.loads(run("--json", "workflow", "status").output)
        single = json.loads(run("--json", "workflow", "status", "R-0001").output)
        assert listed[0]["workflow"] == single["workflow"] == "web-recon-basic@1"
        # gerekçesi olmayan görevde "reason" boş metin değil null (diğer --json çıktıları gibi)
        assert single["reason"] is None
        assert all(t["reason"] is None for t in single["tasks"])

        r = run(
            "workflow", "run", str(src), "--yes", "--non-interactive", "-i", "target=192.0.2.10"
        )
        assert r.exit_code == 6
        assert "iptal edildi" in run("workflow", "cancel", "R-0002").output
        assert (
            json.loads(run("--json", "workflow", "status", "R-0002").output)["status"]
            == "CANCELLED"
        )
    finally:
        STATE._app = None
        STATE.workspace = None
