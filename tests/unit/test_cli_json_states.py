"""``--json`` çıktıları taramanın her durumunda şemaya uyar (B-03).

Önceden komut kurulamadan reddedilen tarama (bilinmeyen profil, yasak ham argüman) ``risk=""``
yazıyordu; ``cli-history`` şemasındaki enum'a uymuyordu. Şimdi gerçek risk yazılır; eski
workspace'lerde kayıtlı ``""`` değerleri de okunurken aynı kuralla hesaplanır (veritabanı
taşınmaz)."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from orbis.cli.main import app
from orbis.cli.state import STATE
from orbis.core.exceptions import InputError
from tests.conftest import FIXTURES
from tests.unit.test_cli_json_schemas import check, cli  # noqa: F401 — fixture

pytestmark = pytest.mark.usefixtures("cli")

runner = CliRunner()
STATES = (
    "PENDING",
    "VALIDATING",
    "AWAITING_APPROVAL",
    "READY",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "TIMEOUT",
    "CANCELLED",
    "REJECTED",
    "DECLINED",
)


def cmd(*args: str, code: int = 0, stdin: str | None = None) -> None:
    r = runner.invoke(app, list(args), input=stdin, catch_exceptions=False)
    assert r.exit_code == code, r.output


def rejected(*args: str) -> None:
    """Komut kurulamadan reddedilen tarama (hata, ``orbis`` giriş noktasında koda çevrilir)."""
    r = runner.invoke(app, list(args))
    assert isinstance(r.exception, InputError), r.output


def by_id(history: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {h["id"]: h for h in history}


def db(home: Path) -> Path:
    return home / "data" / "workspaces" / "lab" / "project.db"


def _workspace(fake_web_tools: Path, wordlist: Path) -> None:
    cmd("init", "lab", "--accept-terms")
    cmd("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")
    cmd("config", "set", "wordlists.web.standard", str(wordlist))


def test_rejected_before_build_records_real_risk(fake_web_tools: Path, wordlist: Path) -> None:
    _workspace(fake_web_tools, wordlist)
    # Bilinmeyen profil: profil riski yok → aracın manifest riski (nmap: active-light).
    rejected("scan", "services", "192.0.2.10", "--profile", "bogus", "--yes")
    # Yasak ham argüman: standard (active-light), -A yükseltmesiyle active.
    rejected("scan", "services", "192.0.2.10", "--advanced", "--raw-args", "-A", "--yes")
    # Kapsam reddi (komut kurulmuş): komutun riski.
    check("scan", "scan", "services", "203.0.113.9", "--profile", "fast", "--yes", code=3)
    history = by_id(check("history", "history"))
    assert {h["state"] for h in history.values()} == {"REJECTED"}
    assert history["0001"]["risk"] == "active-light"
    assert history["0002"]["risk"] == "active"
    assert history["0003"]["risk"] == "active-light"


def test_every_state_and_command_matches_schema(fake_web_tools: Path, wordlist: Path) -> None:
    """Gerçek yollar: tamamlanan, zaman aşımı, reddedilen, vazgeçilen, içe aktarılan tarama ve
    onay bekleyen workflow görevleri; sonra 8 komutun hepsi şemaya göre doğrulanır."""
    _workspace(fake_web_tools, wordlist)
    check("scan", "scan", "services", "192.0.2.10", "--yes")
    (fake_web_tools / "nmap-sleep").write_text("30")
    timed_out = check("scan", "scan", "services", "192.0.2.11", "--timeout", "1", "--yes", code=1)
    assert timed_out["state"] == "TIMEOUT"
    (fake_web_tools / "nmap-sleep").unlink()
    rejected("scan", "services", "192.0.2.12", "--profile", "bogus", "--yes")
    cmd("scan", "services", "192.0.2.13", stdin="n\n", code=4)  # vazgeçildi
    cmd("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))
    wf = FIXTURES / "workflows" / "web-recon-basic.yaml"
    run = check(
        "workflow-status",
        *("workflow", "run", str(wf), "-i", "target=192.0.2.10", "--non-interactive", "--yes"),
        code=6,
    )
    assert "AWAITING_APPROVAL" in {t["status"] for t in run["tasks"]}

    history = check("history", "history")
    assert {"COMPLETED", "TIMEOUT", "REJECTED", "DECLINED"} <= {h["state"] for h in history}
    _all_commands()


def test_legacy_empty_risk_is_computed_on_read(
    fake_web_tools: Path, wordlist: Path, isolated_home: Path
) -> None:
    """Eski sürümlerin ``risk=""`` kayıtları, her durumda: saklanan araç ve profilden hesaplanır;
    araç artık kurulu değilse "bilinmiyor" anlamındaki yedek değer ``intrusive``."""
    _workspace(fake_web_tools, wordlist)
    for target in ("192.0.2.10", "192.0.2.11", "192.0.2.12", "192.0.2.13"):
        cmd("scan", "services", target, "--profile", "fast", "--dry-run")
        cmd("scan", "services", target, "--profile", "fast", "--yes")
    cmd("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))
    assert STATE._app is not None
    STATE._app.close()
    STATE._app = None
    profiles = ("fast", "deep", "custom", "bogus", "import")
    with closing(sqlite3.connect(db(isolated_home))) as c:
        ids = [r[0] for r in c.execute("SELECT short_id FROM scans ORDER BY short_id")]
        assert len(ids) == 5
        c.execute("UPDATE scans SET risk = ''")
        for sid, profile in zip(ids, profiles, strict=True):
            c.execute("UPDATE scans SET profile = ? WHERE short_id = ?", (profile, sid))
        # Her durum için bir kayıt daha (eski sürümün yazabileceği tüm durumlar).
        c.row_factory = sqlite3.Row
        template = dict(c.execute("SELECT * FROM scans WHERE short_id = ?", (ids[0],)).fetchone())
        for n, state in enumerate(STATES, start=10):
            row = {**template, "id": str(uuid.uuid4()), "short_id": f"{n:04d}", "state": state}
            names = ", ".join(row)
            marks = ", ".join("?" for _ in row)
            c.execute(f"INSERT INTO scans ({names}) VALUES ({marks})", list(row.values()))  # noqa: S608
        c.execute("UPDATE scans SET tool_id = 'gone' WHERE short_id = '0010'")
        c.commit()

    history = by_id(check("history", "history", "--limit", "100"))
    assert {h["state"] for h in history.values()} >= set(STATES)
    risks = [history[sid]["risk"] for sid in ids]
    # fast: active-light; deep: active; custom: active; bogus / import: manifest (active-light)
    assert risks == ["active-light", "active", "active", "active-light", "active-light"]
    assert history["0010"]["risk"] == "intrusive"  # kurulu olmayan araç: bilinmiyor
    assert all(h["risk"] for h in history.values())
    _all_commands()


def _all_commands() -> None:
    check("history", "history", "--limit", "100")
    for t in ("host", "service", "endpoint", "technology"):
        check("assets-list", "assets", "list", "--type", t)
    check("findings-list", "findings", "list")
    check("scope-check", "scope", "check", "192.0.2.10")
    check("scope-check", "scope", "check", "203.0.113.9", code=3)
    check("plugin-list", "plugin", "list", "--no-health")
    for run in check("workflow-status", "workflow", "status"):
        check("workflow-status", "workflow", "status", run["run"])
    check("assets-suggestions", "assets", "suggestions", "--state", "all")
    check("scan", "scan", "services", "192.0.2.10", "--dry-run")
