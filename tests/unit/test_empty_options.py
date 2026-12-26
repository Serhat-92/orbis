"""Boş verilen seçenek "verilmemiş" sayılmaz; reddedilir (B-05).

Önceden ``--ports ""`` yok sayılıyor ve profilin ``--top-ports 1000``'i çalışıyordu. Aynı kalıp
(boş değer = varsayılan) başka seçeneklerde de vardı: ``--raw-args ""``, ``--timeout 0``,
``scope add --tests ""`` (tüm test türlerini, müdahaleci dahil, veriyordu), ``report generate
--name ""``, ``replay run --parser ""`` ve ``assets suggestions accept --canonical ""``."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis.cli.main import app
from orbis.core.exceptions import OrbisError
from tests.conftest import FIXTURES
from tests.unit.test_cli_json_schemas import L3_URLS, cli  # noqa: F401 — fixture

pytestmark = pytest.mark.usefixtures("cli")
runner = CliRunner()


def ok(*args: str) -> str:
    r = runner.invoke(app, list(args), catch_exceptions=False)
    assert r.exit_code == 0, r.output
    return r.output


def refused(*args: str) -> str:
    """Orbis hatasının kodu (``E####``) ya da kullanım hatası için ``usage``."""
    r = runner.invoke(app, list(args))
    assert r.exit_code != 0, f"kabul edildi: {args}"
    if isinstance(r.exception, OrbisError):
        return r.exception.code
    assert r.exit_code == 2, r.output
    return "usage"


def lab(fake_web_tools: Path) -> None:
    ok("init", "lab", "--accept-terms")
    ok("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")


def test_empty_ports_is_refused_with_e1001(fake_web_tools: Path) -> None:
    lab(fake_web_tools)
    for value in ("", " "):
        assert refused("scan", "services", "192.0.2.10", "--ports", value, "--dry-run") == "E1001"
        assert refused("scan", "run", "nmap", "192.0.2.10", "--ports", value, "--dry-run") == (
            "E1001"
        )
    assert "-p 22,80" in ok("scan", "services", "192.0.2.10", "--ports", "22,80", "--dry-run")


def test_empty_raw_args_and_zero_timeout_are_refused(fake_web_tools: Path) -> None:
    lab(fake_web_tools)
    base = ("scan", "services", "192.0.2.10", "--dry-run")
    assert refused(*base, "--advanced", "--raw-args", "") == "E1000"
    assert refused(*base, "--advanced", "--raw-args", "  ") == "E1000"
    assert refused(*base, "--timeout", "0") == "E1000"
    assert refused("scan", "web", "http://192.0.2.10:18080/", "--dry-run", "--timeout", "0") == (
        "E1000"
    )


def test_empty_scope_tests_is_refused(fake_web_tools: Path) -> None:
    lab(fake_web_tools)
    for value in ("", ",", " , "):
        assert refused("scope", "add", "192.0.2.77", "--tests", value) == "usage"
    assert "192.0.2.77" not in ok("scope", "list")


def test_empty_report_name_and_parser_are_refused(fake_web_tools: Path) -> None:
    lab(fake_web_tools)
    ok("import", "nmap", str(FIXTURES / "synthetic/nmap/7.95/basic_services.xml"))
    assert refused("report", "generate", "--name", "") == "E1008"
    assert refused("replay", "run", "0001", "--parser", "") == "E5002"


def test_empty_canonical_is_refused(fake_web_tools: Path) -> None:
    (fake_web_tools / "fixture-httpx").write_text("httpx/1.13/l3.jsonl")
    ok("init", "lab", "--accept-terms")
    ok("scope", "add", "192.0.2.0/24", "--tests", "active-web")
    ok("scan", "web", *L3_URLS, "--tool", "httpx", "--favicon", "--yes")
    assert "S-0001" in ok("assets", "suggestions")  # öneriler listelenirken hesaplanır
    code = refused("assets", "suggestions", "accept", "S-0001", "--canonical", "")
    assert code == "E1014"
