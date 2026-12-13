"""Topluluk adaptörleri lab'a karşı (Faz 6, dal 4): gerçek Nuclei, yerel lab şablonlarıyla.

- Şablonlar ``plugins/orbis-nuclei/lab-templates`` altındadır; nuclei şablon indirmez
  (``-duc``), interactsh kullanmaz (``-ni``). Hedef yalnızca lab (127.0.0.1:18080).
- Subfinder burada çalıştırılmaz: pasif kaynakları internettedir (plan dal 4 riskleri).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import select

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.config import Config
from orbis.core.models.enums import ParseStatus, Risk, ScanState, TestType
from orbis.plugins.trust import TrustStore
from orbis.scope.rules import RuleAction, RuleKind
from orbis.storage.tables import Finding
from tests.integration.conftest import LAB_HOST, LAB_PORTS, require_tool

pytestmark = pytest.mark.integration

NUCLEI = Path(__file__).parents[2] / "plugins" / "orbis-nuclei"
TEMPLATES = NUCLEI / "lab-templates"
SAFE = ("-etags", "intrusive,dos,fuzz,bruteforce,brute-force,oast")


@pytest.fixture
def plugin_app(isolated_home: Path, lab_url: str) -> Iterator[Application]:
    TrustStore(Config()).add_dev(NUCLEI)
    app = Application(resolver=None)
    app.workspaces.init("lab")
    app.scope.add_rule(app.scope.build_rule(LAB_HOST, RuleAction.INCLUDE, (TestType.ACTIVE_WEB,)))
    app.scope.add_rule(app.scope.build_rule(LAB_PORTS, RuleAction.INCLUDE, kind=RuleKind.PORT))
    yield app
    app.close()


async def test_nuclei_lab_templates(plugin_app: Application, lab_url: str) -> None:
    require_tool("nuclei")
    raw = ("-t", str(TEMPLATES), "-s", "info,low,medium", *SAFE)
    prepared = await plugin_app.scans.prepare(
        "nuclei", ScanRequest((lab_url,), "custom", raw_args=raw)
    )
    assert prepared.allowed, prepared.rejection
    assert prepared.spec.risk is Risk.ACTIVE  # müdahaleci etiketler dışlandı
    out = await plugin_app.scans.execute(prepared, approved_via="--yes")
    assert out.state is ScanState.COMPLETED, out
    assert out.parse_status is ParseStatus.OK
    with plugin_app.db.session() as s:
        found = {f.type: f.severity for f in s.scalars(select(Finding))}
    assert found["nuclei:orbis-lab-nginx"] == "info"
    assert found["nuclei:orbis-lab-backup-dir"] == "low"
    assert "nuclei:orbis-lab-intrusive-marker" not in found
    assert "nginx" in {t.name for t in plugin_app.inventory.technologies()}
