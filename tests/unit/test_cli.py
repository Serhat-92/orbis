from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis.cli.main import app
from orbis.cli.state import STATE

runner = CliRunner()


@pytest.fixture(autouse=True)
def fresh_state(isolated_home: Path):  # type: ignore[no-untyped-def]
    STATE._app = None
    STATE.workspace = None
    yield
    if STATE._app is not None:
        STATE._app.close()
    STATE._app = None


def run(*args: str, input: str | None = None):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args), input=input, catch_exceptions=False)


def test_full_flow(fake_nmap_path: Path) -> None:
    assert run("init", "lab", "--accept-terms").exit_code == 0
    assert run("scope", "add", "192.0.2.0/24", "--tests", "active-discovery").exit_code == 0
    assert run("scope", "check", "192.0.2.10").exit_code == 0
    assert run("scope", "check", "203.0.113.1").exit_code == 3

    r = run("scan", "services", "192.0.2.10", "--dry-run")
    assert r.exit_code == 0 and "Dry-run" in r.output and "-sV" in r.output

    r = run("scan", "services", "192.0.2.10", "--profile", "fast", input="n\n")
    assert r.exit_code == 4  # onay reddedildi = kullanıcı iptali (spec 6.3)

    r = run("scan", "services", "192.0.2.10", "--profile", "fast", "--yes")
    assert r.exit_code == 0, r.output
    assert "COMPLETED" in r.output

    r = run("assets", "list")
    assert "192.0.2.10" in r.output
    r = run("assets", "show", "192.0.2.10")
    assert "OpenSSH" in r.output and "scans/" in r.output
    assert "0002" in run("history").output
    assert "Servis" in run("workspace", "info").output


def test_raw_args_require_advanced(fake_nmap_path: Path) -> None:
    run("init", "lab", "--accept-terms")
    run("scope", "add", "192.0.2.0/24")
    from orbis.core.exceptions import InputError

    with pytest.raises(InputError):
        run("scan", "services", "192.0.2.10", "--raw-args", "-Pn", "--dry-run")
    r = run("scan", "services", "192.0.2.10", "--raw-args", "-Pn", "--advanced", "--dry-run")
    assert r.exit_code == 0


def test_kb() -> None:
    run("init", "lab", "--accept-terms")
    assert "sürümünü" in run("kb", "param", "nmap", "--", "-sV").output
    assert "Kapsam" in run("kb", "error", "E3002").output


def test_terms_required_non_interactive() -> None:
    r = runner.invoke(app, ["init", "lab"])
    assert r.exit_code == 2


def test_sudo_dry_run_preview(fake_nmap_path: Path) -> None:
    from tests.conftest import FAKE_TOOLS

    (fake_nmap_path / "sudo").symlink_to(FAKE_TOOLS / "fake_sudo")
    run("init", "lab", "--accept-terms", "--advanced")
    run("scope", "add", "192.0.2.0/24")
    r = run("scan", "services", "192.0.2.10", "--raw-args", "-sS", "--dry-run")
    assert r.exit_code == 3 and "--sudo" in r.output
    r = run("scan", "services", "192.0.2.10", "--raw-args", "-sS", "--sudo", "--dry-run")
    assert r.exit_code == 0 and "sudo -n --" in r.output and "yalnızca bu araç süreci" in r.output


def test_phase2_cli_flow(fake_web_tools: Path, wordlist: Path) -> None:
    import json as _json

    run("init", "lab", "--accept-terms")
    run("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")
    run("config", "set", "wordlists.web.standard", str(wordlist))
    assert "192.0.2.10" in run("scan", "services", "192.0.2.10", "--yes").output

    out = run("--json", "suggest").output
    sugg = _json.loads(out)
    assert {s["adapter"] for s in sugg} >= {"whatweb", "ffuf"}

    r = run("scan", "web", "http://192.0.2.10:18080/", "--dry-run")
    assert r.exit_code == 0 and "--follow-redirect=never" in r.output
    r = run("scan", "run", "ffuf", "http://192.0.2.10:18080/", "--yes")
    assert r.exit_code == 0, r.output
    n = next(s["number"] for s in sugg if s["adapter"] == "whatweb")
    assert run("suggest", "run", str(n), "--yes").exit_code == 0

    eps = _json.loads(run("--json", "assets", "list", "--type", "endpoint").output)
    assert {"http://192.0.2.10:18080/admin", "http://192.0.2.10:18080/"} <= {e["url"] for e in eps}
    techs = _json.loads(run("--json", "assets", "list", "--type", "technology").output)
    assert "nginx" in {t["name"] for t in techs}
    hist = _json.loads(run("--json", "history").output)
    assert [h["tool"] for h in hist][:3] == ["whatweb", "ffuf", "nmap"]

    rep = _json.loads(run("--json", "report", "generate", "--name", "cli").output)
    assert Path(rep["path"]).read_text().startswith("# Keşif Raporu")
    assert "/admin" in run("assets", "show", "192.0.2.10").output


def test_json_requires_noninteractive(fake_web_tools: Path) -> None:
    from orbis.core.exceptions import InputError

    run("init", "lab", "--accept-terms")
    run("scope", "add", "192.0.2.0/24")
    with pytest.raises(InputError):
        run("--json", "scan", "services", "192.0.2.10")
    import json as _json

    data = _json.loads(run("--json", "scan", "services", "192.0.2.10", "--dry-run").output)
    assert data["allowed"] is True and data["argv"][0] == "nmap"


def test_import_config_plugin_doctor_cli(fake_web_tools: Path) -> None:
    import json as _json

    from tests.conftest import FIXTURES

    run("init", "lab", "--accept-terms")
    r = run("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))
    assert r.exit_code == 0 and "İçe aktarıldı" in r.output
    hosts = _json.loads(run("--json", "assets", "list").output)
    assert {h["scope_status"] for h in hosts} == {"candidate"}  # kapsam boş → aday
    assert _json.loads(run("--json", "history").output)[0]["origin"] == "import"

    run("config", "set", "tools.httpx.executable", "httpx")
    assert _json.loads(run("--json", "config", "get", "tools.httpx.executable").output) == {
        "tools.httpx.executable": "httpx"
    }
    plugins = _json.loads(run("--json", "plugin", "list").output)
    assert {p["id"] for p in plugins} >= {"nmap", "ffuf", "whatweb", "httpx", "gobuster"}
    doc = _json.loads(run("--json", "doctor").output)
    assert {t["id"]: t["status"] for t in doc["tools"]}["gobuster"] == "warn"


def test_mode_controls_explanations(fake_nmap_path: Path) -> None:
    run("init", "adv", "--accept-terms", "--advanced")
    run("scope", "add", "192.0.2.0/24")
    out = run("scan", "services", "192.0.2.10", "--dry-run").output
    assert "Parametre" not in out  # Advanced: açıklamalar istenirse
    assert "Parametre" in run("scan", "services", "192.0.2.10", "--dry-run", "--explain").output


def test_scope_check_json(fake_nmap_path: Path) -> None:
    """``--json scope check`` makine okunur karar verir (önceden insan okunur metin basıyordu)."""
    import json as _json

    run("init", "lab", "--accept-terms")
    run("scope", "add", "192.0.2.0/24", "--tests", "active-discovery")
    r = run("--json", "scope", "check", "192.0.2.10")
    assert r.exit_code == 0
    ok = _json.loads(r.output)
    assert ok["allowed"] is True and ok["reason"].startswith("include:")
    assert ok["matched_rules"] and ok["test_type"] == "active-discovery"
    r = run("--json", "scope", "check", "203.0.113.1")
    assert r.exit_code == 3
    denied = _json.loads(r.output)
    assert denied == {
        "target": "203.0.113.1",
        "test_type": "active-discovery",
        "allowed": False,
        "reason": "default-deny",
        "matched_rules": [],
        "resolved_addresses": [],
        "warnings": [],
    }


def test_json_timestamps_are_iso8601_utc(fake_nmap_path: Path) -> None:
    """``--json`` zaman damgaları ISO 8601, açık UTC; önceden ``str(datetime)`` idi
    (``2026-12-16 11:57:49.707413``: boşluk, saat dilimi yok)."""
    import json as _json
    from datetime import UTC, datetime

    run("init", "lab", "--accept-terms")
    run("scope", "add", "192.0.2.0/24")
    run("scan", "services", "192.0.2.10", "--yes")
    values = [_json.loads(run("--json", "history").output)[0]["created_at"]]
    host = _json.loads(run("--json", "assets", "list").output)[0]
    values += [host["first_seen"], host["last_seen"]]
    for v in values:
        assert v.endswith("Z") and "T" in v, v
        assert datetime.fromisoformat(v).tzinfo == UTC


def test_json_value_conversions() -> None:
    from datetime import UTC, date, datetime, timedelta, timezone

    from orbis.cli.state import json_value
    from orbis.core.models.enums import ScanState

    assert json_value(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02T03:04:05Z"
    plus3 = timezone(timedelta(hours=3))
    assert json_value(datetime(2026, 1, 2, 6, 4, 5, tzinfo=plus3)) == "2026-01-02T03:04:05Z"
    assert json_value(datetime(2026, 1, 2, tzinfo=UTC)) == "2026-01-02T00:00:00Z"
    assert json_value(date(2026, 1, 2)) == "2026-01-02"
    assert json_value(ScanState.COMPLETED) == "COMPLETED"


def test_json_list_order_is_deterministic_for_ties(tmp_path: Path) -> None:
    """Aynı porttaki servisler (farklı host) belirlenimci sırada: port, taşıma, host. Önceden
    yalnızca porta göre sıralanıyordu; eşitlikte sıra veritabanına kalıyordu."""
    import json as _json
    import re

    from tests.conftest import FIXTURES

    src = (FIXTURES / "synthetic/nmap/7.94/basic_services.xml").read_text()
    head, rest = src.split("<host ", 1)
    host, tail = rest.split("</host>", 1)
    host = "<host " + host + "</host>"
    # 192.0.2.3 önce içe aktarılır; sözlük sırasında 192.0.2.20 önce gelir
    second = re.sub(r'addr="192\.0\.2\.10"', 'addr="192.0.2.20"', host)
    first = re.sub(r'addr="192\.0\.2\.10"', 'addr="192.0.2.3"', host)
    xml = tmp_path / "two.xml"
    xml.write_text(head + first + second + tail)
    run("init", "lab", "--accept-terms")
    assert run("import", "nmap", str(xml)).exit_code == 0
    services = _json.loads(run("--json", "assets", "list", "--type", "service").output)
    keys = [(s["port"], s["transport"], s["host"]) for s in services]
    assert keys == sorted(keys)
    assert [s["host"] for s in services if s["port"] == 80] == ["192.0.2.20", "192.0.2.3"]
