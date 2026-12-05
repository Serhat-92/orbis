"""Lab entegrasyon testleri (spec 17.6).

Araçlar YALNIZCA lab ortamına (lab/docker-compose.yml) karşı çalıştırılır:
- Hedef host 127.0.0.1, portlar yalnızca lab'ın yayınladığı portlar.
- Test workspace'inin kapsamı da bunu zorlar: ip 127.0.0.1 + port kuralı. Platform,
  lab dışındaki bir porta yönelik her işlemi kendisi reddeder.

Lab çalışmıyorsa testler atlanır; ARACIM_LAB_REQUIRED=1 (CI) ise başarısız olur.
"""

from __future__ import annotations

import os
import shutil
import socket
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from aracim.adapters.base import ScanRequest
from aracim.core.application import Application
from aracim.core.models.enums import ScanState, TestType
from aracim.core.services.scan import ScanOutcome
from aracim.scope.rules import RuleAction, RuleKind

LAB_DIR = Path(__file__).parents[2] / "lab"
LAB_HOST = "127.0.0.1"
LAB_WEB_PORT = 18080
LAB_SSH_PORT = 12222
LAB_PORTS = f"{LAB_WEB_PORT},{LAB_SSH_PORT}"


def _unavailable(reason: str) -> None:
    if os.environ.get("ARACIM_LAB_REQUIRED") == "1":
        pytest.fail(f"Lab gerekli ama kullanılamıyor: {reason}")
    pytest.skip(f"Lab kullanılamıyor ({reason}): docker compose -f lab/docker-compose.yml up -d")


@pytest.fixture(scope="session")
def lab_url() -> str:
    url = os.environ.get("ARACIM_LAB_URL")
    if not url:
        _unavailable("ARACIM_LAB_URL tanımlı değil")
    assert url is not None
    parts = urlsplit(url)
    if parts.hostname != LAB_HOST or parts.port != LAB_WEB_PORT:
        pytest.fail(f"ARACIM_LAB_URL yalnızca http://{LAB_HOST}:{LAB_WEB_PORT}/ olabilir: {url}")
    with socket.socket() as s:
        s.settimeout(2)
        if s.connect_ex((LAB_HOST, LAB_WEB_PORT)) != 0:
            _unavailable(f"{LAB_HOST}:{LAB_WEB_PORT} yanıt vermiyor")
    return f"http://{LAB_HOST}:{LAB_WEB_PORT}/"


def require_tool(name: str) -> None:
    if shutil.which(name) is None and not os.environ.get(f"ARACIM_TOOLS_{name.upper()}_EXECUTABLE"):
        if os.environ.get("ARACIM_LAB_REQUIRED") == "1":
            pytest.fail(f"{name} kurulu değil (CI'da tüm araçlar gerekli)")
        pytest.skip(f"{name} kurulu değil")


@pytest.fixture
def lab_app(isolated_home: Path, lab_url: str) -> Iterator[Application]:
    app = Application(resolver=None)
    app.workspaces.init("lab")
    app.scope.add_rule(
        app.scope.build_rule(
            LAB_HOST,
            RuleAction.INCLUDE,
            (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB),
            note="lab: docker compose yayınlanmış portları",
        )
    )
    app.scope.add_rule(app.scope.build_rule(LAB_PORTS, RuleAction.INCLUDE, kind=RuleKind.PORT))
    wordlist = str(LAB_DIR / "wordlist-small.txt")
    for profile in ("fast", "standard", "deep"):
        app.config.set(f"wordlists.web.{profile}", wordlist)
    yield app
    app.close()


async def run_scan(
    app: Application,
    tool: str,
    target: str,
    *,
    raw_args: tuple[str, ...] = (),
    **options: object,
) -> ScanOutcome:
    request = ScanRequest(targets=(target,), options=options, raw_args=raw_args)
    prepared = await app.scans.prepare(tool, request)
    assert prepared.allowed, prepared.rejection
    outcome = await app.scans.execute(prepared, approved_via="--yes")
    assert outcome.state is ScanState.COMPLETED, outcome
    return outcome
