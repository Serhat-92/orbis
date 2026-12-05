from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from aracim.cli.main import app
from aracim.cli.state import STATE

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
    assert r.exit_code == 1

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
    from aracim.core.exceptions import InputError

    with pytest.raises(InputError):
        run("scan", "services", "192.0.2.10", "--raw-args", "-Pn", "--dry-run")
    r = run("scan", "services", "192.0.2.10", "--raw-args", "-Pn", "--advanced", "--dry-run")
    assert r.exit_code == 0


def test_kb() -> None:
    run("init", "lab", "--accept-terms")
    assert "Servis" in run("kb", "param", "nmap", "--", "-sV").output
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
