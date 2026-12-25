"""scripts/changelog.py: parçaları doğrulama ve sürüm PR'ında CHANGELOG.md'ye birleştirme."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "changelog.py"


@pytest.fixture(scope="module")
def cl() -> ModuleType:
    spec = importlib.util.spec_from_file_location("changelog", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["changelog"] = module
    spec.loader.exec_module(module)
    return module


BASE = """# Changelog

Giriş.

## [Unreleased]

### Security (konu A)
- mevcut girdi 1

### Fixed
- mevcut girdi 2

## [1.0.0rc2] - 2026-12-20

### Added
- eski
"""


def _write(d: Path, files: dict[str, str]) -> None:
    (d / "changelog.d").mkdir(exist_ok=True)
    for name, text in files.items():
        (d / "changelog.d" / name).write_text(text, encoding="utf-8")


def test_types_match_the_changelog_headings(cl: ModuleType) -> None:
    assert cl.TYPES == {
        "breaking": "KIRICI",
        "security": "Security",
        "added": "Added",
        "changed": "Changed",
        "fixed": "Fixed",
        "docs": "Docs",
    }


def test_build_keeps_unreleased_entries_then_fragments_by_type(
    cl: ModuleType, tmp_path: Path
) -> None:
    _write(
        tmp_path,
        {
            "README.md": "açıklama",
            "130.fixed.md": "- düzeltme\n",
            "nse.breaking.md": "# nmap: NSE\n- **KIRICI:** `--script` yasak.\n",
            "120.security.md": "# kapsam\n- dışlanan adres reddedilir.\n  ikinci satır\n",
        },
    )
    frags, errors = cl.load(tmp_path)
    assert errors == [] and [f.path.name for f in frags] == [
        "nse.breaking.md",
        "120.security.md",
        "130.fixed.md",
    ]
    out = cl.build(BASE, frags, "1.0.0rc3", "2026-12-23")
    assert out.startswith(
        "# Changelog\n\nGiriş.\n\n## [Unreleased]\n\n## [1.0.0rc3] - 2026-12-23\n"
    )
    section = out.split("## [1.0.0rc3] - 2026-12-23\n", 1)[1].split("## [1.0.0rc2]", 1)[0]
    assert section == (
        "\n### Security (konu A)\n- mevcut girdi 1\n\n### Fixed\n- mevcut girdi 2\n\n"
        "### KIRICI (nmap: NSE)\n- **KIRICI:** `--script` yasak.\n\n"
        "### Security (kapsam)\n- dışlanan adres reddedilir.\n  ikinci satır\n\n"
        "### Fixed\n- düzeltme\n\n"
    )
    assert out.endswith("## [1.0.0rc2] - 2026-12-20\n\n### Added\n- eski\n")


def test_build_refuses_an_empty_release(cl: ModuleType) -> None:
    empty = BASE.split("### Security", maxsplit=1)[0] + "## [1.0.0rc2] - 2026-12-20\n"
    with pytest.raises(ValueError, match="girdi yok"):
        cl.build(empty, [], "1.0.0rc3", "2026-12-23")


def test_cli_build_merges_and_deletes_fragments(tmp_path: Path) -> None:
    """Betiği kopyada çalıştırır: CHANGELOG.md yazılır, parçalar silinir, README kalır."""
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "changelog.py").write_text(SCRIPT.read_text())
    (tmp_path / "CHANGELOG.md").write_text(BASE)
    _write(tmp_path, {"README.md": "x", "1.fixed.md": "- d\n"})
    cmd = [sys.executable, str(tmp_path / "scripts" / "changelog.py")]
    r = subprocess.run([*cmd, "pending"], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == "changelog.d/1.fixed.md"
    r = subprocess.run(
        [*cmd, "build", "--version", "1.0.0rc3", "--date", "2026-12-23"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in (tmp_path / "changelog.d").iterdir()) == ["README.md"]
    assert "### Fixed\n- d\n" in (tmp_path / "CHANGELOG.md").read_text()


def test_cli_check_rejects_a_bad_fragment(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "changelog.py").write_text(SCRIPT.read_text())
    _write(tmp_path, {"1.breaking.md": "- alan silindi\n"})
    r = subprocess.run(
        [sys.executable, str(tmp_path / "scripts" / "changelog.py"), "check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 1 and "KIRICI" in r.stderr


def test_repository_fragments_are_valid(cl: ModuleType) -> None:
    _frags, errors = cl.load(ROOT)
    assert errors == []


def test_current_unreleased_entries_go_into_the_next_release_intact(
    cl: ModuleType, tmp_path: Path
) -> None:
    """[Unreleased]'deki her mevcut satır (boş olabilir), sonraki sürüm bölümüne eksiksiz ve aynı
    sırayla, parçalardan önce girer."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[Unreleased\]\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    unreleased = [ln for ln in m[1].splitlines() if ln.strip()]
    frags, _ = cl.load(ROOT)
    _write(tmp_path, {"zz-test.fixed.md": "- test parçası\n"})
    extra, _ = cl.load(tmp_path)
    out = cl.build(text, [*frags, *extra], "9.9.9", "2026-12-23")
    m2 = re.search(r"^## \[9\.9\.9\] - 2026-12-23\n(.*?)^## \[", out, re.S | re.M)
    assert m2 is not None
    released = [ln for ln in m2[1].splitlines() if ln.strip()]
    assert released[: len(unreleased)] == unreleased
    assert released[-2:] == ["### Fixed", "- test parçası"]
    assert re.search(r"^## \[Unreleased\]\n\n## \[9\.9\.9\]", out, re.M)
    rest = text[m.end() - len("## [") :]  # eski sürüm bölümleri olduğu gibi kalır
    assert out.endswith(rest) and out.startswith(text[: m.start()])


def test_rc3_section_carries_the_audit_fixes() -> None:
    """1.0.0rc3 bölümü: [Unreleased]'deki denetim girdileri ve iki parça eksiksiz girdi."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[1\.0\.0rc3\] - \d{4}-\d{2}-\d{2}\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    for heading in (
        "### KIRICI (nmap: NSE ham argümanda yasak)",
        "### Security (kapsam: dışlanmış adrese çözülen ad)",
        "### Security (nmap: kapsam dışı trafik)",
        "### Security (ham argüman: getopt önekleri)",
        "### Security (ham argüman: tire sayısı)",
        "### Changed (CHANGELOG parçaları)",
        "### Docs (denetim ifade düzeltmeleri)",
    ):
        assert heading in m[1]


def test_rc4_section_carries_the_three_fragments() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[1\.0\.0rc4\] - \d{4}-\d{2}-\d{2}\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    for heading in (
        "### Added (nmap: deep profili lab kaydı)",
        "### Fixed (İngilizce arayüz)",
        "### Docs (demo: v1.0.0rc3 kaydı)",
    ):
        assert heading in m[1]


def test_rc5_section_carries_the_tui_fix_and_closure_docs() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[1\.0\.0rc5\] - \d{4}-\d{2}-\d{2}\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    assert "### Fixed (TUI: odak)" in m[1] and "### Docs (v1.0 kapanış belgeleri)" in m[1]


def test_rc6_section_carries_every_trial_fix() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[1\.0\.0rc6\] - \d{4}-\d{2}-\d{2}\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    for item in ("(B-01)", "(B-03)", "(B-05)", "(B-06)", "(B-10)", "(B-11)", "sekme kendiliğinden"):
        assert item in m[1], item


def test_1_0_0_section_has_the_release_notes_and_the_unmet_criterion() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[1\.0\.0\] - \d{4}-\d{2}-\d{2}\n(.*?)^## \[", text, re.S | re.M)
    assert m is not None
    for item in ("(KIRICI)", "### Known limits", "**not met yet**", "### Türkçe özet"):
        assert item in m[1], item
    assert "VARIANT" not in m[1] and "Draft" not in m[1]
    assert not (ROOT / "docs" / "release-notes-1.0.0.md").exists()
