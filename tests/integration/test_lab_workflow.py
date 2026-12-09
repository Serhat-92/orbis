"""Faz 4: ``web-recon-basic`` workflow'u lab'a karşı uçtan uca (gerçek araçlar).

nmap → HTTP servislerini seç → whatweb → onaylı ffuf → rapor. Hedef yalnızca lab'dır
(127.0.0.1, portlar 12222/18080); test çalıştırmadan önce bunu doğrular.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from orbis.core.application import Application
from orbis.core.services.workflow_executor import SilentUI
from orbis.workflow.loader import load_workflow
from orbis.workflow.state import RunState, TaskState
from tests.integration.conftest import LAB_HOST, LAB_PORTS, LAB_WEB_PORT, require_tool

pytestmark = pytest.mark.integration
WF = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-lab.yaml"


def test_web_recon_basic_end_to_end(lab_app: Application, lab_url: str) -> None:
    for tool in ("nmap", "whatweb", "ffuf"):
        require_tool(tool)
    wf = load_workflow(WF)
    services = wf.step("services")
    # Ön doğrulama: workflow yalnızca lab'a gidebilir
    assert set(str(services.with_["ports"]).split(",")) == set(LAB_PORTS.split(","))
    inputs = {"target": LAB_HOST}
    assert inputs["target"] == "127.0.0.1"

    ex = lab_app.workflow_executor(SilentUI())
    run = asyncio.run(ex.start(wf, WF, inputs))
    assert run.status is RunState.PAUSED, [(t.label, t.status, t.reason) for t in run.tasks]
    item = f"{LAB_HOST}:tcp/{LAB_WEB_PORT}"
    assert run.task("tech", item).status is TaskState.COMPLETED
    dirs = run.task("dirs", item)
    assert dirs.status is TaskState.AWAITING_APPROVAL and dirs.scan_short_id is None
    assert {t.item_key for t in run.tasks if t.step_id == "tech"} == {item}  # ssh seçilmedi

    ex.approve(run.short_id, "dirs", all_items=True)
    run = asyncio.run(ex.execute(run.short_id))
    assert run.status is RunState.COMPLETED, [(t.label, t.status, t.reason) for t in run.tasks]

    # Tek varlık ağacı: aynı servis, üç aracın kaynağıyla
    view = lab_app.inventory.show(LAB_HOST)
    http = next(s for s in view.services if s.port == LAB_WEB_PORT)
    assert {src.tool_id for src in view.service_sources[http.id]} >= {"nmap", "whatweb", "ffuf"}
    paths = {e.path for e in view.endpoints[http.id]}
    assert {"/admin", "/backup", "/robots.txt"} <= paths

    # Kanıt bağlantılı rapor
    report = lab_app.layout.root / str((run.task("report").output or {})["report"])
    text = report.read_text()
    assert "## 3. Bulgular" in text and "`scans/" in text and "ffuf -u" in text
    assert f"http://{LAB_HOST}:{LAB_WEB_PORT}/admin" in text
