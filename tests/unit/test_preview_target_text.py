"""Önizlemedeki hedef açıklaması kapsam kararını söyler (B-06).

Önceden kapsamca reddedilen hedefin parametre açıklaması da "Hedef (kapsam kontrolünden geçti)"
diyordu: açıklamayı adaptör, kapsam kararından önce ve karardan habersiz yazıyordu. Metni artık
çekirdek, karara göre bağlar."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis import i18n
from orbis.cli.main import app
from tests.unit.test_cli_json_schemas import cli  # noqa: F401 — fixture

pytestmark = pytest.mark.usefixtures("cli")
runner = CliRunner()


def preview(*args: str, code: int) -> dict[str, str]:
    r = runner.invoke(app, ["--json", *args, "--dry-run"], catch_exceptions=False)
    assert r.exit_code == code, r.output
    return {e["token"]: e["summary"] for e in json.loads(r.output)["explanations"]}


def setup() -> None:
    for args in (
        ("init", "lab", "--accept-terms"),
        ("scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web"),
        ("scope", "exclude", "192.0.2.66"),
    ):
        r = runner.invoke(app, list(args), catch_exceptions=False)
        assert r.exit_code == 0, r.output


def test_denied_and_allowed_targets_in_one_preview(fake_web_tools: Path) -> None:
    setup()
    texts = preview("scan", "services", "192.0.2.10", "203.0.113.9", "192.0.2.66", code=3)
    assert texts["192.0.2.10"] == "Hedef (kapsam kontrolünden geçti)"
    assert "geçti" not in texts["203.0.113.9"] and "default-deny" in texts["203.0.113.9"]
    assert "geçti" not in texts["192.0.2.66"] and "exclude:" in texts["192.0.2.66"]


def test_denied_web_target(fake_web_tools: Path) -> None:
    setup()
    texts = preview("scan", "web", "http://203.0.113.9:8080/", code=3)
    (summary,) = [s for t, s in texts.items() if "203.0.113.9" in t]
    assert "geçti" not in summary and "default-deny" in summary


def test_english_texts(fake_web_tools: Path) -> None:
    setup()
    i18n.set_language("en")
    try:
        texts = preview("scan", "services", "192.0.2.10", "203.0.113.9", code=3)
    finally:
        i18n.set_language("tr")
    assert texts["192.0.2.10"] == "Target (passed the scope check)"
    assert "passed" not in texts["203.0.113.9"]
    assert texts["203.0.113.9"].startswith("Target (out of scope")
