"""Spec 6.4 olay sistemi: Faz 5'te TUI için yayınlanmaya başlayan olaylar."""

from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.events import (
    APPROVAL_REQUESTED,
    ASSET_CREATED,
    ASSET_UPDATED,
    OBSERVATION_CREATED,
    PARSE_COMPLETED,
    SCAN_PROGRESS,
    SCAN_STATE_CHANGED,
    SCOPE_CANDIDATE_FOUND,
    WORKFLOW_RUN_STATE_CHANGED,
    WORKFLOW_TASK_STATE_CHANGED,
    Event,
)
from orbis.core.models.enums import TestType
from orbis.core.progress import parse_progress
from orbis.scope.rules import RuleAction
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState
from tests.unit.test_workflow_state import EK_D


@pytest.fixture
def events(app: Application) -> list[Event]:
    got: list[Event] = []
    app.bus.subscribe("*", got.append)
    return got


def of(events: list[Event], type_: str) -> list[Event]:
    return [e for e in events if e.type == type_]


async def _scan(app: Application) -> str:
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    out = await app.scans.execute(p, approved_via="--yes")
    return out.short_id


async def test_scan_publishes_lifecycle_inventory_and_approval(
    app: Application, fake_nmap_path: Path, events: list[Event]
) -> None:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    sid = await _scan(app)
    (approval,) = of(events, APPROVAL_REQUESTED)
    assert approval.data == {
        "source": "scan",
        "scan": sid,
        "tool": "nmap",
        "risk": "active-light",
        "strong": False,
    }
    states = [(e.data["from"], e.data["to"]) for e in of(events, SCAN_STATE_CHANGED)]
    assert ("RUNNING", "COMPLETED") in states or states[-1][1] == "COMPLETED"
    assert of(events, PARSE_COMPLETED)[0].correlation_id == sid
    (obs,) = of(events, OBSERVATION_CREATED)
    assert obs.data["count"] > 0 and obs.correlation_id == sid
    (created,) = of(events, ASSET_CREATED)
    assert created.data["hosts"] >= 1 and created.data["services"] >= 1
    assert all(e.workspace == "lab" for e in events)

    events.clear()
    await _scan(app)  # aynı servisler yeniden görülür: güncelleme
    assert of(events, ASSET_UPDATED) and not of(events, ASSET_CREATED)


async def test_candidate_found_once_per_new_candidate(
    app: Application, fake_nmap_path: Path, events: list[Event]
) -> None:
    rule = app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    app.scope.add_rule(rule)
    await _scan(app)
    assert not of(events, SCOPE_CANDIDATE_FOUND)  # kapsam içi
    app.scope.remove_rule(rule.id)
    app.scans.recompute_scope()
    found = [e.data for e in of(events, SCOPE_CANDIDATE_FOUND)]
    assert {"value": "192.0.2.10", "kind": "host"} in found
    assert len(found) == len({d["value"] for d in found})  # her aday bir kez
    app.scans.recompute_scope()  # zaten aday: yeniden duyurulmaz
    assert len(of(events, SCOPE_CANDIDATE_FOUND)) == len(found)


def test_workflow_store_publishes_task_run_and_approval(
    app: Application, tmp_path: Path, events: list[Event]
) -> None:
    source = tmp_path / "wrb.yaml"
    source.write_bytes(EK_D.read_bytes())
    store = app.workflow_runs
    store.create_run(load_workflow(source), source)
    store.transition_run("R-0001", RunState.RUNNING)
    store.add_task("R-0001", "services")
    store.transition_task("R-0001", "services", TaskState.WAITING_DEPS)
    store.transition_task("R-0001", "services", TaskState.AWAITING_APPROVAL, reason="onay")
    store.transition_task("R-0001", "services", TaskState.RUNNING)

    runs = of(events, WORKFLOW_RUN_STATE_CHANGED)
    assert [(e.data["old"], e.data["new"]) for e in runs] == [("PENDING", "RUNNING")]
    tasks = of(events, WORKFLOW_TASK_STATE_CHANGED)
    assert [(e.data["old"], e.data["new"]) for e in tasks] == [
        ("PENDING", "WAITING_DEPS"),
        ("WAITING_DEPS", "AWAITING_APPROVAL"),
        ("AWAITING_APPROVAL", "RUNNING"),
    ]
    assert tasks[-1].data["attempt"] == 1 and tasks[-1].correlation_id == "R-0001"
    (approval,) = of(events, APPROVAL_REQUESTED)
    assert approval.data == {
        "source": "workflow",
        "run": "R-0001",
        "step": "services",
        "item": "",
        "reason": "onay",
    }


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Stats: 0:00:12 elapsed; SYN Stealth Scan Timing: About 42.10% done", {"percent": 42.1}),
        (":: Progress: [120/4614] :: Job [1/1] :: 50 req/sec", {"done": 120, "total": 4614}),
        ("22/tcp open ssh", None),
    ],
)
def test_parse_progress(line: str, expected: dict[str, float] | None) -> None:
    assert parse_progress(line) == expected
    assert SCAN_PROGRESS == "scan.progress"


async def test_scope_rule_change_recomputes_inventory_status(
    app: Application, fake_nmap_path: Path, events: list[Event]
) -> None:
    """Önceden kapsam durumları yalnızca tarama sonrası hesaplanıyordu; scope add/remove'dan
    sonra envanter, rapor ve TUI eski işareti gösteriyordu."""
    rule = app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    app.scope.add_rule(rule)
    await _scan(app)
    status = {h.ip: h.scope_status for h in app.inventory.hosts()}
    assert status["192.0.2.10"] == "in_scope"
    app.scope.remove_rule(rule.id)
    assert {h.ip: h.scope_status for h in app.inventory.hosts()}["192.0.2.10"] == "candidate"
    assert any(e.data.get("value") == "192.0.2.10" for e in of(events, SCOPE_CANDIDATE_FOUND))
    app.scope.add_rule(rule.model_copy(update={"id": "r9"}))
    assert {h.ip: h.scope_status for h in app.inventory.hosts()}["192.0.2.10"] == "in_scope"
