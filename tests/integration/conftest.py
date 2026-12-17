"""Lab entegrasyon testleri (spec 17.6).

Araçlar YALNIZCA lab ortamına (lab/docker-compose.yml) karşı çalıştırılır:
- Hedef host 127.0.0.1, portlar yalnızca lab'ın yayınladığı portlar.
- Test workspace'inin kapsamı da bunu zorlar: ip 127.0.0.1 + port kuralı. Platform,
  lab dışındaki bir porta yönelik her işlemi kendisi reddeder.

Lab çalışmıyorsa testler atlanır; ORBIS_LAB_REQUIRED=1 (CI) ise başarısız olur.
"""

from __future__ import annotations

import os
import shutil
import socket
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ScanState, TestType
from orbis.core.services.scan import ScanOutcome
from orbis.scope.rules import RuleAction, RuleKind

LAB_DIR = Path(__file__).parents[2] / "lab"
LAB_HOST = "127.0.0.1"
LAB_HOST2 = "127.0.0.2"  # yalnızca korelasyon Seviye 3 senaryosu ("iki host, aynı uygulama")
LAB_WEB_PORT = 18080
LAB_SSH_PORT = 12222
LAB_TLS_A_PORT = 18443  # uygulama A: 127.0.0.1 ve 127.0.0.2
LAB_TLS_B_PORT = 18444  # uygulama B: 127.0.0.2
LAB_PORTS = f"{LAB_WEB_PORT},{LAB_SSH_PORT},{LAB_TLS_A_PORT},{LAB_TLS_B_PORT}"


def _unavailable(reason: str) -> None:
    if os.environ.get("ORBIS_LAB_REQUIRED") == "1":
        pytest.fail(f"Lab gerekli ama kullanılamıyor: {reason}")
    pytest.skip(
        f"Lab kullanılamıyor ({reason}): "
        "lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d"
    )


@pytest.fixture(scope="session")
def lab_url() -> str:
    url = os.environ.get("ORBIS_LAB_URL")
    if not url:
        _unavailable("ORBIS_LAB_URL tanımlı değil")
    assert url is not None
    parts = urlsplit(url)
    if parts.hostname != LAB_HOST or parts.port != LAB_WEB_PORT:
        pytest.fail(f"ORBIS_LAB_URL yalnızca http://{LAB_HOST}:{LAB_WEB_PORT}/ olabilir: {url}")
    with socket.socket() as s:
        s.settimeout(2)
        if s.connect_ex((LAB_HOST, LAB_WEB_PORT)) != 0:
            _unavailable(f"{LAB_HOST}:{LAB_WEB_PORT} yanıt vermiyor")
    return f"http://{LAB_HOST}:{LAB_WEB_PORT}/"


def require_tool(name: str) -> None:
    if shutil.which(name) is None and not os.environ.get(f"ORBIS_TOOLS_{name.upper()}_EXECUTABLE"):
        if os.environ.get("ORBIS_LAB_REQUIRED") == "1":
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
    # 127.0.0.2 açık bir kural (127.0.0.0/8 değil); portlar yalnızca lab'ın yayınladıkları
    app.scope.add_rule(
        app.scope.build_rule(
            LAB_HOST2,
            RuleAction.INCLUDE,
            (TestType.ACTIVE_WEB,),
            note="lab: ikinci host (korelasyon Seviye 3)",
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
