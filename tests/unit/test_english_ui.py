"""İngilizce arayüzde Türkçe kalan metinler (1.0 lab demosunda görüldü, docs/demo.md R8).

``test_i18n.test_main_commands_in_english`` yalnızca Türkçe karakter arar; ``Parametre``, ``sn``,
``Konum``, ``Scans`` gibi Türkçe karaktersiz kalıntıları yakalamaz. Bu testler metnin kendisini
denetler; Türkçe arayüz ve ``--json`` çıktısı değişmez.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

from orbis import i18n
from orbis.core.application import Application
from orbis.workflow.suggestions import Suggestion
from tests.unit.test_findings import ep, seed
from tests.unit.test_i18n import _orbis, tool

ROOT = Path(__file__).parents[2]
RULES = ROOT / "src" / "orbis" / "rules"


@pytest.fixture
def en() -> Iterator[None]:
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def _env(tmp_path: Path, lang: str) -> dict[str, str]:
    return {
        **os.environ,
        "ORBIS_LANG": lang,
        "ORBIS_HOME": str(tmp_path / f"data-{lang}"),
        "ORBIS_CONFIG_HOME": str(tmp_path / f"config-{lang}"),
        "COLUMNS": "200",
        "NO_COLOR": "1",
    }


def _run(env: dict[str, str], *args: str) -> str:
    r = _orbis(env, *args)
    assert r.returncode == 0, (args, r.stdout + r.stderr)
    return r.stdout + r.stderr


def _scan_session(env: dict[str, str]) -> dict[str, str]:
    _run(env, "init", "lab", "--accept-terms")
    _run(env, "scope", "add", "192.0.2.0/24", "--tests", "active-discovery,active-web")
    return {
        "dry": _run(env, "scan", "services", "192.0.2.10", "--ports", "22,80", "--dry-run"),
        "run": _run(env, "scan", "services", "192.0.2.10", "--ports", "22,80", "--yes"),
        "info": _run(env, "workspace", "info"),
    }


def test_cli_labels_in_english(tmp_path: Path, fake_nmap_path: Path) -> None:
    out = _scan_session(_env(tmp_path, "en"))
    # Komut önizlemesi
    assert re.search(r"Parameter\s+Description", out["dry"]), out["dry"]
    assert "Parametre" not in out["dry"]
    assert re.search(r"Timeout\s+\d+ s\b", out["dry"]) and " sn" not in out["dry"]
    assert re.search(r"\bScan\s+0001\b", out["run"]) and "Scans" not in out["run"]
    # Envanter özeti (sahte nmap: 2 host, 4 servis); tekil biçim aşağıda
    assert "Inventory: +2 hosts, +4 services" in out["run"]
    # workspace info
    assert re.search(r"^Location\s", out["info"], re.M) and "Konum" not in out["info"]
    assert re.search(r"^Mode\s", out["info"], re.M)
    assert re.search(r"^Scans\s+1\s*$", out["info"], re.M)  # sayı satırı çoğul kalır


def test_turkish_ui_is_unchanged(tmp_path: Path, fake_nmap_path: Path) -> None:
    out = _scan_session(_env(tmp_path, "tr"))
    assert re.search(r"Parametre\s+Açıklama", out["dry"])
    assert re.search(r"Zaman aşımı\s+\d+ sn\b", out["dry"])
    assert re.search(r"\bTarama\s+0001\b", out["run"])
    assert "Envanter: +2 host, +4 servis" in out["run"]
    assert re.search(r"^Konum\s", out["info"], re.M) and re.search(
        r"^Tarama\s+1\s*$", out["info"], re.M
    )


def _cli(app: Application, *args: str) -> str:
    from typer.testing import CliRunner

    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    STATE._app, STATE.workspace = app, "lab"
    try:
        r = CliRunner().invoke(cli, list(args), catch_exceptions=False)
        assert r.exit_code == 0, r.output
        return r.output
    finally:
        STATE._app = None
        STATE.workspace = None


def _suggestions() -> list[Suggestion]:
    # Gerekçe kural dosyasındaki Türkçe metindir; CI'da web araçları kurulu olmadığı için öneri
    # hesaplanmaz, bu yüzden hesaplama yerine konur (gösterim denetlenir).
    reason = "Web servisinde hangi teknolojilerin çalıştığını öğrenmek için"
    return [Suggestion(1, "whatweb", "standard", "http://192.0.2.10/", reason, "web-tech", "x")]


@pytest.mark.parametrize(
    ("lang", "expected", "absent"),
    [
        ("en", "To learn which", "Web servisinde"),
        ("tr", "Web servisinde", "To learn"),
    ],
)
def test_suggestion_reasons_follow_the_ui_language(
    app: Application, monkeypatch: pytest.MonkeyPatch, lang: str, expected: str, absent: str
) -> None:
    from orbis.cli.commands import suggest

    monkeypatch.setattr(suggest, "compute", _suggestions)
    i18n.set_language(lang)
    try:
        for args in (("suggest",), ()):
            out = _cli(app, *args) if args else _print_after_scan(app)
            assert expected in out and absent not in out, out
    finally:
        i18n.set_language("tr")


def _print_after_scan(app: Application) -> str:
    """Taramadan sonra basılan "sonraki adımlar" bloğu (scan.py → print_suggestions)."""
    from orbis.cli.commands.suggest import print_suggestions
    from orbis.cli.render.console import console
    from orbis.cli.state import STATE

    STATE._app, STATE.workspace = app, "lab"
    try:
        with console.capture() as cap:
            print_suggestions(header="x")
        return cap.get()
    finally:
        STATE._app = None
        STATE.workspace = None


def test_finding_titles_and_columns_in_english(app: Application, en: None) -> None:
    seed(app, ep("s1", "ffuf_json@1", "/admin", 403))
    listing = _cli(app, "findings", "list")
    assert "Location" in listing and "Konum" not in listing
    assert "Yönetim paneli" not in listing and "Admin" in listing
    shown = _cli(app, "findings", "show", "F-0001")
    assert "Yönetim paneli" not in shown and "Admin" in shown
    tree = _cli(app, "assets", "show", "192.0.2.10")
    assert "Yönetim paneli" not in tree and "Admin" in tree
    # --json sözleşmesi değişmez: kayıttaki başlık olduğu gibi
    [row] = json.loads(_cli(app, "--json", "findings", "list"))
    assert row["title"] == "Yönetim paneli erişilebilir"


def test_rule_texts_are_in_the_catalog() -> None:
    """Kural dosyalarındaki öneri gerekçeleri ve bulgu başlık/açıklamaları çeviri kataloğunda."""
    found, problems = tool().extract()
    assert problems == []
    texts: list[str] = []
    for rule in yaml.safe_load((RULES / "suggestions.yaml").read_text(encoding="utf-8")):
        texts += [step["reason"] for step in rule["suggest"]]
    for rule in yaml.safe_load((RULES / "findings.yaml").read_text(encoding="utf-8")):
        texts.append(rule["title"])
        if rule.get("description"):
            texts.append(rule["description"].strip())
    missing = [t for t in texts if t not in found]
    assert not missing, missing


def test_pgettext_separates_singular_label_from_count(en: None) -> None:
    assert i18n._("Tarama") == "Scan"
    assert i18n.pgettext("sayı", "Tarama") == "Scans"
    i18n.set_language("tr")
    assert i18n.pgettext("sayı", "Tarama") == "Tarama"


def test_inventory_counts_use_singular_and_plural(en: None) -> None:
    from orbis.cli.commands.scan import inventory_parts

    one = {
        "hosts_created": 1,
        "services_created": 1,
        "endpoints_created": 1,
        "technologies_created": 1,
    }
    assert inventory_parts(one) == ["+1 host", "+1 service", "+1 endpoint", "+1 technology"]
    two = {k: 2 for k in one}
    assert inventory_parts(two) == ["+2 hosts", "+2 services", "+2 endpoints", "+2 technologies"]
    i18n.set_language("tr")
    assert inventory_parts(one) == ["+1 host", "+1 servis", "+1 endpoint", "+1 teknoloji"]
