"""Faz 4 dal 9: şablonlar, list/history, --dry-run, başarısızlık sorusu, kalıcı "tümünü onayla",
rapordaki workflow özeti. Sahte araçlar; hedefler 192.0.2.0/24."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from orbis.core.application import Application
from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.core.services.workflow_executor import SilentUI
from orbis.core.services.workflows import adapter_infos
from orbis.scope.rules import RuleAction
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState
from orbis.workflow.templates import resolve_source, template_names, templates_dir
from orbis.workflow.validation import validate

T = TaskState


@pytest.fixture
def lab(app: Application, fake_web_tools: Path, wordlist: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    for profile in ("fast", "standard", "deep"):
        app.config.set(f"wordlists.web.{profile}", str(wordlist))
    return app


# ------------------------------------------------------------------ şablonlar


def test_three_templates_are_bundled_and_valid(app: Application) -> None:
    assert template_names() == ["dns-recon", "quick-inventory", "web-recon-basic"]
    infos = adapter_infos(app.adapters)
    for name in template_names():
        wf = load_workflow(templates_dir() / f"{name}.yaml")
        assert wf.id == name
        v = validate(wf, infos, "0.3.0")
        assert v.ok, (name, v.errors)


def test_dns_recon_never_scans(app: Application) -> None:
    wf = load_workflow(templates_dir() / "dns-recon.yaml")
    assert {s.uses for s in wf.steps} == {"dnsx", "builtin/report"}


def test_resolve_source(tmp_path: Path) -> None:
    assert resolve_source("web-recon-basic").name == "web-recon-basic.yaml"
    f = tmp_path / "mine.yaml"
    f.write_text("x")
    assert resolve_source(str(f)) == f
    for bad in ("nope", "../etc/passwd", "web-recon-basic.yaml"):
        with pytest.raises(InputError):
            resolve_source(bad)


# ------------------------------------------------------------------ kuru çalıştırma


async def test_dry_run_previews_without_creating_anything(lab: Application) -> None:
    wf = load_workflow(templates_dir() / "web-recon-basic.yaml")
    steps = await lab.workflow_executor().dry_run(wf, {"target": "192.0.2.10"})
    by_step = {d.step: d for d in steps}
    services = by_step["services"].preview
    assert services is not None and services.argv[0] == "nmap"
    assert "-p" in services.argv and services.decisions[0][1] is True
    assert by_step["tech"].preview is None and "çalışma anında" in by_step["tech"].note
    assert lab.workflow_runs.list() == [] and lab.inventory.history(10) == []
    rejected = await lab.workflow_executor().dry_run(wf, {"target": "203.0.113.9"})
    assert "REDDEDİLECEK" in {d.step: d for d in rejected}["services"].note


# ------------------------------------------------------------------ başarısızlık sorusu


def _slow_wf(tmp_path: Path) -> Path:
    p = tmp_path / "slow.yaml"
    p.write_text(
        yaml.safe_dump(
            {
                "id": "slow",
                "name": "slow",
                "version": 1,
                "steps": [
                    {"id": "a", "uses": "nmap", "timeout": 1, "with": {"targets": "192.0.2.10"}},
                    {"id": "b", "uses": "nmap", "needs": ["a"], "with": {"targets": "192.0.2.11"}},
                ],
            }
        )
    )
    return p


class AskUI(SilentUI):
    interactive = True

    def __init__(self, answers: list[str]) -> None:
        super().__init__()
        self.answers = answers
        self.asked: list[str] = []

    def ask_failure(self, label: str, status: str, reason: str) -> Any:
        self.asked.append(f"{label}:{status}")
        return self.answers.pop(0)


async def test_failure_prompt_retry_then_skip(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-sleep-192.0.2.10").write_text("30")
    ui = AskUI(["retry", "skip"])
    src = _slow_wf(tmp_path)
    run = await lab.workflow_executor(ui).start(load_workflow(src), src, {})
    assert ui.asked == ["a:TIMEOUT", "a:TIMEOUT"]
    assert run.task("a").status is T.SKIPPED and run.task("a").attempts == 2
    assert run.task("b").status is T.COMPLETED  # atlanan bağımlılık engellemez
    decisions = [e["answer"] for e in lab.audit.read() if e["event"] == "workflow.failure_decision"]
    assert decisions == ["retry", "skip"]


async def test_failure_prompt_stop_cancels_run(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-sleep-192.0.2.10").write_text("30")
    src = _slow_wf(tmp_path)
    run = await lab.workflow_executor(AskUI(["stop"])).start(load_workflow(src), src, {})
    assert run.status is RunState.CANCELLED
    assert run.task("a").status is T.CANCELLED and run.task("b").status is T.CANCELLED


async def test_rejected_is_never_offered_a_retry(lab: Application, tmp_path: Path) -> None:
    p = tmp_path / "rej.yaml"
    p.write_text(
        yaml.safe_dump(
            {
                "id": "r",
                "name": "r",
                "version": 1,
                "steps": [{"id": "a", "uses": "nmap", "with": {"targets": "203.0.113.9"}}],
            }
        )
    )
    ui = AskUI([])
    run = await lab.workflow_executor(ui).start(load_workflow(p), p, {})
    assert run.task("a").status is T.REJECTED and ui.asked == []


# ------------------------------------------------------------------ "tümünü onayla" kalıcı


async def test_approve_all_survives_resume_but_not_for_reruns(
    lab: Application, tmp_path: Path, fake_web_tools: Path
) -> None:
    (fake_web_tools / "nmap-fixture").write_text("synthetic/nmap/7.95/basic_services.xml")
    wf_path = tmp_path / "multi.yaml"
    wf_path.write_text(
        yaml.safe_dump(
            {
                "id": "multi",
                "name": "multi",
                "version": 1,
                "steps": [
                    {"id": "svc", "uses": "nmap", "with": {"targets": "192.0.2.10"}},
                    {
                        "id": "web",
                        "uses": "builtin/select",
                        "needs": ["svc"],
                        "with": {"from": "svc", "where": {"name": {"in": ["http"]}}},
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
            }
        )
    )
    ex = lab.workflow_executor(SilentUI())
    run = await ex.start(load_workflow(wf_path), wf_path, {})
    waiting = [t for t in run.tasks if t.step_id == "dirs"]
    assert len(waiting) == 2 and all(t.status is T.AWAITING_APPROVAL for t in waiting)
    first, second = sorted(waiting, key=lambda t: t.item_key)
    store = lab.workflow_runs
    # Önceki etkileşimli oturumda ilk öğede "tümünü onayla" seçilmiş; ikinci öğe bir kez
    # başlamış ve yarım kalmış (deneme > 0) → tümünü onayla onu kapsamaz
    store.update_task(run.short_id, "dirs", first.item_key, approved_via="interactive-all")
    store.transition_task(run.short_id, "dirs", T.RUNNING, item_key=second.item_key)
    store.transition_task(run.short_id, "dirs", T.INTERRUPTED, item_key=second.item_key)
    store.transition_task(run.short_id, "dirs", T.AWAITING_APPROVAL, item_key=second.item_key)
    run = await ex.execute(run.short_id)
    assert run.task("dirs", first.item_key).status is T.COMPLETED
    assert run.task("dirs", second.item_key).status is T.AWAITING_APPROVAL
    assert run.status is RunState.PAUSED


# ------------------------------------------------------------------ rapor ve CLI


async def test_report_carries_workflow_summary(lab: Application, tmp_path: Path) -> None:
    src = templates_dir() / "quick-inventory.yaml"
    run = await lab.workflow_executor(SilentUI()).start(
        load_workflow(src), src, {"target": "192.0.2.10", "ports": "12222,18080"}
    )
    assert run.status is RunState.COMPLETED, [(t.label, t.status, t.reason) for t in run.tasks]
    text = (lab.layout.root / str((run.task("report").output or {})["report"])).read_text()
    assert f"**Workflow çalışması:** {run.short_id} (quick-inventory v1)" in text
    assert "| services | COMPLETED | 1 |" in text


def test_cli_list_history_dry_run(lab: Application) -> None:
    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    STATE._app, STATE.workspace = lab, "lab"
    runner = CliRunner()

    def run(*args: str) -> Any:
        return runner.invoke(cli, list(args), catch_exceptions=False)

    try:
        names = [t["name"] for t in json.loads(run("--json", "workflow", "list").output)]
        assert names == ["dns-recon", "quick-inventory", "web-recon-basic"]
        r = run("workflow", "run", "quick-inventory", "--dry-run", "-i", "target=192.0.2.10")
        assert r.exit_code == 0 and "Kuru çalıştırma" in r.output and "nmap" in r.output
        assert lab.workflow_runs.list() == []
        r = run("workflow", "run", "quick-inventory", "--dry-run", "-i", "target=203.0.113.9")
        assert r.exit_code == 3
        assert "Henüz workflow çalışması yok" in run("workflow", "history").output
        r = run(
            "workflow",
            "run",
            "quick-inventory",
            "--yes",
            "--non-interactive",
            "-i",
            "target=192.0.2.10",
            "-i",
            "ports=22,80",
        )
        assert r.exit_code == 0, r.output
        hist = json.loads(run("--json", "workflow", "history").output)
        assert hist[0]["run"] == "R-0001" and hist[0]["status"] == "COMPLETED"
        assert hist[0]["tasks"] == {"COMPLETED": 2}
        assert "R-0001" in run("workflow", "history").output
    finally:
        STATE._app = None
        STATE.workspace = None
