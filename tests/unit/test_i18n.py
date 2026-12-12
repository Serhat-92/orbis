"""Yerelleştirme (spec 12.7, Faz 5 dal 2): gettext kataloğu, dil seçimi, KB ve İngilizce CLI."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from orbis import i18n
from orbis.cli.render import console as console_mod
from orbis.core.config import Config
from orbis.core.exceptions import ConfigError, InputError, OrbisError
from orbis.knowledge.service import KnowledgeService

ROOT = Path(__file__).parents[2]
TURKISH = re.compile("[çğıöşüÇĞİÖŞÜ]")


def tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("orbis_i18n_tool", ROOT / "scripts" / "i18n.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["orbis_i18n_tool"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def lang() -> Iterator[None]:
    yield
    i18n.set_language("tr")


# ------------------------------------------------------------------ katalog
def test_every_marked_string_is_translated_and_mo_is_current() -> None:
    """Kabul kriteri: her _() metni iki dilde var; f-string veya değişkenle _() yok; .mo güncel."""
    assert tool().check() == []


def test_mo_compiler_is_deterministic_and_readable_by_gettext(tmp_path: Path) -> None:
    t = tool()
    po = t.read_po()
    assert t.compile_mo(po) == t.compile_mo(t.read_po())
    import gettext

    (tmp_path / "en" / "LC_MESSAGES").mkdir(parents=True)
    (tmp_path / "en" / "LC_MESSAGES" / "orbis.mo").write_bytes(t.compile_mo(po))
    tr = gettext.translation("orbis", tmp_path, languages=["en"])
    assert tr.gettext("Kapsam") == "Scope"
    assert tr.gettext("bilinmeyen metin") == "bilinmeyen metin"  # eksik → kaynak metin


def test_placeholders_match_between_languages() -> None:
    ph = re.compile(r"\{[^{}]*\}")
    for e in tool().read_po().values():
        for out in e.msgstr:
            assert sorted(ph.findall(out)) == sorted(ph.findall(e.msgid)), e.msgid


def test_extractor_rejects_non_literal_calls(tmp_path: Path) -> None:
    pkg = tmp_path / "orbis"
    pkg.mkdir()
    (pkg / "m.py").write_text(
        'from orbis.i18n import _\nx = 1\n_(f"a {x}")\n_("ok")\n_("a" + "b")\n', encoding="utf-8"
    )
    found, problems = tool().extract(pkg)
    assert set(found) == {"ok"}
    assert len(problems) == 2


# ------------------------------------------------------------------ dil seçimi
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("en", "en"),
        ("en_US.UTF-8", "en"),
        ("tr_TR.UTF-8", "tr"),
        ("de_DE:en_GB", "en"),  # LANGUAGE listesi: ilk desteklenen
        ("C", None),
        ("POSIX", None),
        ("", None),
        ("fr", None),
    ],
)
def test_normalize(value: str, expected: str | None) -> None:
    assert i18n.normalize(value) == expected


def test_language_precedence(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("ORBIS_LANG", "ORBIS_UI_LANGUAGE", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(var, raising=False)
    assert i18n.resolve_language() == "tr"  # varsayılan
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    assert i18n.resolve_language() == "en"  # sistem dili
    Config().set("ui.language", "tr")
    assert i18n.resolve_language() == "tr"  # config sistemden önce
    monkeypatch.setenv("ORBIS_LANG", "en")
    assert i18n.resolve_language() == "en"  # ORBIS_LANG her şeyden önce
    monkeypatch.setenv("ORBIS_LANG", "xx")
    assert i18n.resolve_language() == "tr"  # geçersiz değer atlanır → config


def test_broken_config_does_not_break_language(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ORBIS_LANG", raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    path = Config().path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("bozuk = [", encoding="utf-8")
    assert i18n.resolve_language() == "en"


def test_ui_language_config_is_validated(isolated_home: Path) -> None:
    Config().set("ui.language", "en")
    with pytest.raises(ConfigError):
        Config().set("ui.language", "de")
    with pytest.raises(ConfigError):
        Config().set("ui.language", "en_US")


def test_set_language_switches_catalog(lang: None) -> None:
    assert i18n.set_language("en") == "en"
    assert i18n._("Kapsam") == "Scope"
    assert i18n.translate("Kapsam") == "Scope"
    assert i18n._("katalogda olmayan") == "katalogda olmayan"
    i18n.set_language("tr")
    assert i18n._("Kapsam") == "Kapsam"


# ------------------------------------------------------------------ hata kodu KB'si
def _raised_codes() -> set[str]:
    codes: set[str] = set()
    for path in (ROOT / "src" / "orbis").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        codes.update(re.findall(r'code\s*=\s*"(E\d{4})"', text))
    return codes


def test_every_error_code_has_kb_entry_in_both_languages() -> None:
    kb = KnowledgeService()
    for code in sorted(_raised_codes()):
        tr, en = kb.error(code, "tr"), kb.error(code, "en")
        assert tr is not None and en is not None, code
        assert tr.title and en.title and not TURKISH.search(en.title), code
        assert not TURKISH.search(en.details + en.fix), code


def test_kb_follows_ui_language(lang: None) -> None:
    i18n.set_language("en")
    entry = KnowledgeService().error("E3002")
    assert entry is not None and entry.title == "Scope violation"
    i18n.set_language("tr")
    entry = KnowledgeService().error("E3002")
    assert entry is not None and entry.title == "Kapsam ihlali"


def test_error_labels_and_kb_title_for_unmarked_messages(
    lang: None, capsys: pytest.CaptureFixture[str]
) -> None:
    i18n.set_language("en")
    console_mod.print_error(InputError(i18n._("Aktif workspace yok."), code="E1006"))
    err = capsys.readouterr().err
    assert "No active workspace." in err and "Details:" in err
    assert err.count("No active workspace") == 1  # çevrilmiş iletide KB başlığı tekrar edilmez
    # Henüz işaretlenmemiş Türkçe ileti: İngilizce KB başlığı önüne eklenir
    console_mod.print_error(OrbisError("çözümlenemedi", code="E5001"))
    assert "Output could not be parsed: çözümlenemedi" in capsys.readouterr().err


# ------------------------------------------------------------------ İngilizce CLI (uçtan uca)
def _orbis(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", "from orbis.cli.main import run; run()", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )


def test_main_commands_in_english(tmp_path: Path, fake_nmap_path: Path) -> None:
    """Kabul kriteri: ``ORBIS_LANG=en`` ile ana komutların çıktısında Türkçe karakter yok."""
    env = {
        **os.environ,
        "ORBIS_LANG": "en",
        "ORBIS_HOME": str(tmp_path / "data"),
        "ORBIS_CONFIG_HOME": str(tmp_path / "config"),
        "COLUMNS": "200",
    }

    def ok(code: int, *args: str) -> str:
        r = _orbis(env, *args)
        out = r.stdout + r.stderr
        assert r.returncode == code, (args, out)
        bad = [ln for ln in out.splitlines() if TURKISH.search(ln)]
        assert not bad, (args, bad)
        return out

    assert "authorized targets only" in ok(0, "--help")
    for group in ("scope", "scan", "assets", "findings", "workflow", "report", "workspace", "kb"):
        ok(0, group, "--help")
    assert "terminal interface" in ok(0, "tui", "--help")
    assert "No active workspace" in ok(2, "scope", "list")
    assert "Workspace created" in ok(0, "init", "lab", "--accept-terms")
    ok(0, "scope", "add", "192.0.2.0/24", "--tests", "active-discovery")
    assert "Value" in ok(0, "scope", "list")
    assert "DENIED" in ok(3, "scope", "check", "203.0.113.5")
    ok(0, "scan", "services", "192.0.2.10", "--profile", "fast", "--dry-run", "--no-explain")
    out = ok(0, "scan", "services", "192.0.2.10", "--profile", "fast", "--yes", "--no-explain")
    assert "Scan 0001: COMPLETED" in out and "Inventory:" in out
    ok(0, "assets", "list")
    ok(0, "history")
    assert "Report:" in ok(0, "report", "generate", "-f", "json")
    assert "Scope violation" in ok(0, "kb", "error", "E3002")
    assert "Unsupported language" in ok(2, "config", "set", "ui.language", "de")
