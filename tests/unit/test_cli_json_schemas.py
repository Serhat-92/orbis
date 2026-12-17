"""``--json`` çıktıları yayımlanmış şemalara uyar (docs/schemas/cli-*.json, docs/stability.md).

Her komut boş ve dolu bir workspace'te, her biçim kolu (önizleme/sonuç, liste/tekil, dört varlık
türü) en az bir kez üretilerek doğrulanır. Şemalar ``additionalProperties: false``: belgelenmemiş
bir alan eklenirse test düşer; alan önce şemaya eklenmeli (yalnızca ekleme serbest, bkz.
tests/compat)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from typer.testing import CliRunner

from orbis.cli.main import app
from orbis.cli.state import STATE
from tests.conftest import FIXTURES

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
COMMANDS = (
    "scan",
    "history",
    "assets-list",
    "findings-list",
    "scope-check",
    "plugin-list",
    "workflow-status",
    "assets-suggestions",
)
runner = CliRunner()


def schema(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SCHEMAS / f"cli-{name}.json").read_text(encoding="utf-8"))
    return data


def check(name: str, *args: str, code: int = 0) -> Any:
    r = runner.invoke(app, ["--json", *args], catch_exceptions=False)
    assert r.exit_code == code, r.output
    data = json.loads(r.output)
    Draft202012Validator(schema(name), format_checker=FormatChecker()).validate(data)
    return data


@pytest.fixture
def cli(isolated_home: Path) -> Iterator[None]:
    STATE._app = None
    STATE.workspace = None
    yield
    if STATE._app is not None:
        STATE._app.close()
    STATE._app = None


def test_schemas_are_valid_draft_2020_12() -> None:
    assert sorted(p.name for p in SCHEMAS.glob("cli-*.json")) == sorted(
        f"cli-{c}.json" for c in COMMANDS
    )
    for name in COMMANDS:
        Draft202012Validator.check_schema(schema(name))


def test_empty_workspace(cli: None) -> None:
    runner.invoke(app, ["init", "lab", "--accept-terms"], catch_exceptions=False)
    assert check("history", "history") == []
    for t in ("host", "service", "endpoint", "technology"):
        assert check("assets-list", "assets", "list", "--type", t) == []
    assert check("findings-list", "findings", "list") == []
    assert check("workflow-status", "workflow", "status") == []
    for state in ("open", "accepted", "rejected", "all"):
        assert check("assets-suggestions", "assets", "suggestions", "--state", state) == []
    denied = check("scope-check", "scope", "check", "192.0.2.10", code=3)
    assert denied["reason"] == "default-deny"


def test_populated_workspace(cli: None, fake_web_tools: Path, wordlist: Path) -> None:
    def cmd(*args: str) -> None:
        r = runner.invoke(app, list(args), catch_exceptions=False)
        assert r.exit_code == 0, r.output

    cmd("init", "lab", "--accept-terms")
    cmd("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")
    cmd("config", "set", "wordlists.web.standard", str(wordlist))

    preview = check("scan", "scan", "services", "192.0.2.10", "--dry-run")
    assert preview["allowed"] is True and preview["scan"] is None
    denied = check("scan", "scan", "services", "203.0.113.9", "--dry-run", code=3)
    assert denied["allowed"] is False and denied["rejection"]
    result = check("scan", "scan", "services", "192.0.2.10", "--yes")
    assert result["state"] == "COMPLETED"
    check("scan", "scan", "run", "ffuf", "http://192.0.2.10:18080/", "--yes")
    check("scan", "scan", "web", "http://192.0.2.10:18080/", "--yes")
    cmd("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))

    history = check("history", "history")
    assert {h["origin"] for h in history} == {"platform", "import"}
    for t in ("host", "service", "endpoint", "technology"):
        assert check("assets-list", "assets", "list", "--type", t), t
    assert check("findings-list", "findings", "list")
    assert check("scope-check", "scope", "check", "192.0.2.10")["allowed"] is True
    assert {p["health"] for p in check("plugin-list", "plugin", "list")} - {None}
    assert {p["health"] for p in check("plugin-list", "plugin", "list", "--no-health")} == {None}

    wf = FIXTURES / "workflows" / "web-recon-basic.yaml"
    run = check(
        "workflow-status",
        *("workflow", "run", str(wf), "-i", "target=192.0.2.10", "--non-interactive", "--yes"),
        code=6,
    )
    assert run["status"] == "PAUSED" and run["tasks"]
    assert check("workflow-status", "workflow", "status", run["run"])["run"] == run["run"]
    assert check("workflow-status", "workflow", "status")[0]["workflow"] == run["workflow"]


L3_URLS = ("https://192.0.2.10:18443/", "https://192.0.2.11:18443/", "https://192.0.2.11:18444/")


def test_assets_suggestions(cli: None, fake_web_tools: Path) -> None:
    """Liste, kabul ve ret çıktıları şemaya uyar (sahte httpx gerçek lab çıktısını döndürür)."""

    def cmd(*args: str) -> None:
        r = runner.invoke(app, list(args), catch_exceptions=False)
        assert r.exit_code == 0, r.output

    (fake_web_tools / "fixture-httpx").write_text("httpx/1.13/l3.jsonl")
    scan = ("scan", "web", *L3_URLS, "--tool", "httpx", "--favicon", "--yes")
    cmd("init", "lab", "--accept-terms")
    cmd("scope", "add", "192.0.2.0/24", "--tests", "active-web")
    cmd(*scan)
    (sug,) = check("assets-suggestions", "assets", "suggestions")
    assert (sug["id"], sug["state"], sug["strong_signals"]) == ("S-0001", "open", 3)
    accepted = check("assets-suggestions", "assets", "suggestions", "accept", "S-0001")
    assert accepted["state"] == "accepted" and accepted["canonical"] == sug["a"]
    assert accepted["decided_at"]
    (again,) = check("assets-suggestions", "assets", "suggestions", "--state", "all")
    assert again["state"] == "accepted"
    cmd("assets", "unmerge", sug["b"])
    # ret çıktısı: ayrı bir workspace'te aynı öneri reddedilir (CLI durumu sıfırlanır)
    assert STATE._app is not None
    STATE._app.close()
    STATE._app = None
    cmd("init", "lab2", "--accept-terms")
    cmd("scope", "add", "192.0.2.0/24", "--tests", "active-web")
    cmd(*scan)
    check("assets-suggestions", "assets", "suggestions")
    rejected = check("assets-suggestions", "assets", "suggestions", "reject", "S-0001")
    assert rejected["state"] == "rejected" and rejected["canonical"] is None
    assert check("assets-suggestions", "assets", "suggestions") == []


def test_workspace_rebuild_cli(cli: None) -> None:
    """``orbis workspace rebuild``: tam yeniden hesap; JSON çıktısı sayılardır (şema dışı)."""
    runner.invoke(app, ["init", "lab", "--accept-terms"], catch_exceptions=False)
    runner.invoke(app, ["import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml")])
    r = runner.invoke(app, ["--json", "workspace", "rebuild"], catch_exceptions=False)
    assert r.exit_code == 0, r.output
    stats = json.loads(r.output)
    assert stats["hosts_updated"] >= 1 and all(isinstance(v, int) for v in stats.values())


def test_paging_returns_slices_of_the_full_list(
    cli: None, fake_web_tools: Path, wordlist: Path
) -> None:
    """--limit/--offset (Faz 7 dal 6): sayfa, tam listenin aynı dilimidir; şema aynı."""

    def cmd(*args: str) -> None:
        r = runner.invoke(app, list(args), catch_exceptions=False)
        assert r.exit_code == 0, r.output

    cmd("init", "lab", "--accept-terms")
    cmd("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")
    cmd("config", "set", "wordlists.web.standard", str(wordlist))
    cmd("scan", "services", "192.0.2.10", "--yes")
    cmd("scan", "run", "ffuf", "http://192.0.2.10:18080/", "--yes")
    cmd("scan", "web", "http://192.0.2.10:18080/", "--yes")
    cmd("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))
    cases = [("findings-list", ("findings", "list"))] + [
        ("assets-list", ("assets", "list", "--type", t))
        for t in ("host", "service", "endpoint", "technology")
    ]
    for name, args in cases:
        full = check(name, *args)
        assert full, args
        assert check(name, *args, "--limit", "1") == full[:1]
        assert check(name, *args, "--limit", "2", "--offset", "1") == full[1:3]
        assert check(name, *args, "--offset", str(len(full))) == []
    hist = check("history", "history")
    assert check("history", "history", "--limit", "1", "--offset", "1") == hist[1:2]
    r = runner.invoke(app, ["--json", "findings", "list", "--limit", "0"])
    assert r.exit_code != 0  # en az 1
