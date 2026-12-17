"""Korelasyon Seviye 3 lab kabulü (Faz 7 dal 5): gerçek httpx, yalnızca lab adres:port'ları.

Lab (lab/README.md): uygulama A https://127.0.0.1:18443/ ve https://127.0.0.2:18443/ (aynı içerik,
aynı sertifika, aynı favicon); uygulama B https://127.0.0.2:18444/ (farklı her şey); web-static
http://127.0.0.1:18080/ favicon'suz (404). Sertifikalar lab açılırken üretilir (lab/gen-certs.sh).

- iki hostta aynı uygulama önerilir; kabul birleştirir;
- ret kaydedilir, yeniden taramada öneri geri gelmez;
- farklı uygulamalar önerilmez; 404 favicon sinyal değildir;
- öneri hesabı, kabul ve ret ağsız ad alanında hiçbir bağlantı denemesi yapmaz.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ScanState
from orbis.storage.tables import EntityAlias, ObservationRow
from tests.integration.conftest import (
    LAB_HOST,
    LAB_HOST2,
    LAB_TLS_A_PORT,
    LAB_TLS_B_PORT,
    _unavailable,
    require_tool,
)
from tests.netguard import run_offline, unavailable

pytestmark = pytest.mark.integration

REPO = Path(__file__).parents[2]
A1 = f"https://{LAB_HOST}:{LAB_TLS_A_PORT}/"
A2 = f"https://{LAB_HOST2}:{LAB_TLS_A_PORT}/"
B2 = f"https://{LAB_HOST2}:{LAB_TLS_B_PORT}/"
PLAIN = f"http://{LAB_HOST}:18080/"


@pytest.fixture
def l3_app(lab_app: Application) -> Application:
    require_tool("httpx")
    for host, port in ((LAB_HOST, LAB_TLS_A_PORT), (LAB_HOST2, LAB_TLS_A_PORT), (LAB_HOST2, 18444)):
        with socket.socket() as s:
            s.settimeout(2)
            if s.connect_ex((host, port)) != 0:
                _unavailable(f"{host}:{port} yanıt vermiyor (lab/gen-certs.sh çalıştırıldı mı?)")
    return lab_app


async def scan(app: Application, *targets: str) -> None:
    p = await app.scans.prepare(
        "httpx", ScanRequest(targets=targets, profile="fast", options={"favicon": True})
    )
    assert p.allowed, p.rejection
    # Favicon URL'leri ayrı kapsam kararıyla
    assert {d.target for d in p.decisions} >= {t + "favicon.ico" for t in targets}
    out = await app.scans.execute(p, approved_via="--yes")
    assert out.state is ScanState.COMPLETED, out


def endpoint(app: Application, url: str) -> dict[str, object]:
    with app.db.session() as s:
        rows = s.scalars(
            select(ObservationRow).where(
                ObservationRow.type == "endpoint", ObservationRow.replay_id.is_(None)
            )
        ).all()
        found = [r.attributes for r in rows if r.attributes.get("url") == url]
    assert found, url
    return found[-1]


async def test_same_app_on_two_hosts_is_suggested_and_accept_merges(l3_app: Application) -> None:
    await scan(l3_app, A1, A2, PLAIN)
    a1, a2 = endpoint(l3_app, A1), endpoint(l3_app, A2)
    assert a1["tls_fingerprint_sha256"] == a2["tls_fingerprint_sha256"]
    assert a1["body_sha256"] == a2["body_sha256"]
    assert "favicon_sha256" in endpoint(l3_app, A1 + "favicon.ico")
    missing = endpoint(l3_app, PLAIN + "favicon.ico")  # web-static'in favicon'u yok
    assert missing["status_code"] == 404 and "favicon_sha256" not in missing

    (sug,) = l3_app.correlation_suggestions.list()
    assert (sug.a, sug.b) == (LAB_HOST, LAB_HOST2)
    strong = {x["kind"] for x in sug.signals if x["strength"] == "strong"}
    assert strong == {"tls", "body", "favicon"}
    with l3_app.db.session() as s:
        assert s.scalars(select(EntityAlias)).all() == []  # kendiliğinden birleştirme yok

    out = l3_app.correlation_suggestions.accept(sug.short_id, canonical=LAB_HOST)
    assert out.state == "accepted"
    assert l3_app.inventory.show(LAB_HOST2).merged_into == LAB_HOST
    assert l3_app.correlation_suggestions.list() == []


async def test_reject_is_recorded_and_never_suggested_again(l3_app: Application) -> None:
    await scan(l3_app, A1, A2)
    (sug,) = l3_app.correlation_suggestions.list()
    l3_app.correlation_suggestions.reject(sug.short_id, note="lab: kasıtlı ret")
    await scan(l3_app, A1, A2)  # aynı işaretler yeniden gözlenir
    assert l3_app.correlation_suggestions.list() == []
    (rej,) = l3_app.correlation_suggestions.list("rejected")
    assert rej.short_id == sug.short_id and rej.note == "lab: kasıtlı ret"
    with l3_app.db.session() as s:
        assert s.scalars(select(EntityAlias)).all() == []


async def test_different_apps_are_not_suggested(l3_app: Application) -> None:
    """A (127.0.0.1) ve B (127.0.0.2): aynı sunucu yazılımı, farklı sertifika/gövde/favicon."""
    await scan(l3_app, A1, B2, PLAIN)
    a, b = endpoint(l3_app, A1), endpoint(l3_app, B2)
    assert a["webserver"] == b["webserver"]  # zayıf işaret ortak
    assert a["tls_fingerprint_sha256"] != b["tls_fingerprint_sha256"]
    assert a["body_sha256"] != b["body_sha256"]
    assert l3_app.correlation_suggestions.list() == []


async def test_suggestion_computation_makes_no_connection(
    l3_app: Application, isolated_home: Path
) -> None:
    """Hesap, liste, kabul ve ret ağsız ad alanında: hiçbir bağlantı denemesi (lab dahil) yok."""
    reason = unavailable()
    if reason:
        pytest.skip(reason)
    await scan(l3_app, A1, A2)  # tarama lab'a gider (bekçi dışında)
    l3_app.close()
    env = {
        "ORBIS_HOME": os.environ["ORBIS_HOME"],
        "ORBIS_CONFIG_HOME": os.environ["ORBIS_CONFIG_HOME"],
        "ORBIS_LANG": "tr",
        "PYTHONPATH": str(REPO / "src"),
        "HOME": str(isolated_home),
    }
    # ``unshare -rn`` süreci ad alanında root'a eşler; orbis root'u reddeder (T11): ad alanı içi
    # root gerçek yetki değildir.
    orbis = [sys.executable, "-m", "orbis", "--i-know-what-i-am-doing"]
    for step in (
        ["--json", "assets", "suggestions"],
        ["--json", "assets", "suggestions", "accept", "S-0001"],
        ["assets", "unmerge", LAB_HOST2],
        ["--json", "assets", "suggestions", "--state", "all"],
    ):
        run = run_offline([*orbis, *step], cwd=isolated_home, env=env)
        assert run.returncode == 0, (step, run.stdout, run.stderr)
        assert run.attempts == [], (step, [a.line for a in run.attempts])
    assert '"state": "accepted"' in run.stdout
    probe = subprocess.run(
        [*orbis[:3], "--json", "assets", "suggestions"],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0 and probe.stdout.strip() == "[]"
