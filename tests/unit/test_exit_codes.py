"""Spec 6.3 çıkış kodları (tablo testi) ve --quiet / --no-color (12.7)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis.cli import main as cli_main
from orbis.cli.exit_codes import ExitCode, for_error
from orbis.cli.main import app as cli
from orbis.cli.render import console as console_mod
from orbis.cli.state import STATE
from orbis.core.exceptions import (
    ExecutionError,
    InputError,
    InvalidTargetError,
    OrbisError,
    ScopeRuleError,
    ScopeViolationError,
    ToolNotFoundError,
)

# Spec 6.3: "`0` başarı, `1` genel hata, `2` kullanım hatası, `3` kapsam reddi,
# `4` kullanıcı iptali, `5` araç bulunamadı." 6 orbis'e özgüdür (belgelenmiş).
SPEC_6_3 = {
    0: "OK",
    1: "ERROR",
    2: "USAGE",
    3: "SCOPE_DENIED",
    4: "CANCELLED",
    5: "TOOL_NOT_FOUND",
    6: "PENDING_APPROVAL",
}


def test_exit_code_table_matches_spec() -> None:
    assert {c.value: c.name for c in ExitCode} == SPEC_6_3


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (ScopeViolationError("x"), 3),
        (ToolNotFoundError("x"), 5),
        (InputError("x"), 2),
        (InvalidTargetError("x"), 2),
        (ScopeRuleError("x"), 2),
        (ExecutionError("x"), 1),
        (OrbisError("x"), 1),
    ],
)
def test_error_to_exit_code(exc: OrbisError, code: int) -> None:
    assert for_error(exc) == code


def _run(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["orbis", *args])
    STATE._app = None
    STATE.workspace = None
    with pytest.raises(SystemExit) as exc:
        cli_main.run()
    STATE._app = None
    return int(exc.value.code or 0)


def test_run_maps_errors_to_spec_codes(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(monkeypatch, "--version") == 0
    assert _run(monkeypatch, "no-such-command") == 2
    assert _run(monkeypatch, "scope", "list") == 2  # aktif workspace yok (E1006)
    assert _run(monkeypatch, "init", "lab", "--accept-terms") == 0
    assert _run(monkeypatch, "scope", "add", "192.0.2.0/24") == 0
    assert _run(monkeypatch, "scope", "check", "203.0.113.1") == 3
    monkeypatch.setenv("ORBIS_TOOLS_NMAP_EXECUTABLE", str(isolated_home / "yok" / "nmap"))
    assert _run(monkeypatch, "scan", "services", "192.0.2.10", "--yes") == 5
    assert "E2001" in capsys.readouterr().err


@pytest.mark.parametrize("raised", [KeyboardInterrupt(), cli_main.typer.Abort()])
def test_interrupt_is_user_cancel(monkeypatch: pytest.MonkeyPatch, raised: BaseException) -> None:
    def boom(**_: object) -> None:
        raise raised

    monkeypatch.setattr(cli_main, "app", boom)
    assert _run(monkeypatch) == 4


def test_typer_130_becomes_4(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_main, "app", lambda **_: 130)  # Typer: Ctrl+C → Exit(130)
    assert _run(monkeypatch) == 4


def test_quiet_and_no_color(isolated_home: Path) -> None:
    runner = CliRunner()
    STATE._app = None
    STATE.workspace = None

    def run(*args: str):  # type: ignore[no-untyped-def]
        return runner.invoke(cli, list(args), catch_exceptions=False)

    try:
        assert run("init", "lab", "--accept-terms").exit_code == 0
        loud = run("scope", "add", "192.0.2.0/24")
        assert loud.exit_code == 0 and "r1" in loud.output
        quiet = run("--quiet", "scope", "add", "198.51.100.0/24")
        assert quiet.exit_code == 0 and quiet.output == ""
        # --json sonuçtur: --quiet ile de basılır
        result = json.loads(run("--quiet", "--json", "report", "generate").output)
        assert result["format"] == "md"
        assert "r1" in run("scope", "list").output  # sonraki çağrı yine konuşur

        run("--no-color", "scope", "list")
        assert console_mod.console.no_color and console_mod.err_console.no_color
        run("scope", "list")
        assert not console_mod.console.no_color
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None
