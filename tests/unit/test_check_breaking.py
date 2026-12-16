"""scripts/check_breaking.py: anlık görüntü değişirse CHANGELOG [Unreleased]'de KIRICI şart."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "check_breaking.py"
spec = importlib.util.spec_from_file_location("check_breaking", SCRIPT)
assert spec is not None and spec.loader is not None
cb = importlib.util.module_from_spec(spec)
sys.modules["check_breaking"] = cb
spec.loader.exec_module(cb)

CHANGELOG = """# Changelog

## [Unreleased]

### Added
- bir şey

## [0.6.0] - 2026-12-15

### Added
- eski
"""


def test_no_snapshot_change_needs_nothing() -> None:
    assert cb.problems(["src/orbis/x.py", "CHANGELOG.md"], [], range(0)) == []


def test_snapshot_change_without_mark_fails() -> None:
    out = cb.problems(["tests/compat/snapshots/sdk-surface.json"], [(6, "- düzeltme")], range(4, 8))
    assert out and "sdk-surface.json" in out[0]


def test_mark_must_be_in_unreleased() -> None:
    snap = ["tests/compat/snapshots/schemas/report-v1.json"]
    unreleased = cb.unreleased_range(CHANGELOG)
    assert 6 in unreleased and 10 not in unreleased
    assert cb.problems(snap, [(6, "- **KIRICI:** alan silindi")], unreleased) == []
    assert cb.problems(snap, [(12, "- **KIRICI:** alan silindi")], unreleased)


def test_added_lines_parses_unified_zero_context_diff() -> None:
    diff = (
        "diff --git a/CHANGELOG.md b/CHANGELOG.md\n--- a/CHANGELOG.md\n+++ b/CHANGELOG.md\n"
        "@@ -5,0 +6,2 @@ ## [Unreleased]\n+- **KIRICI:** x\n+- y\n@@ -20 +22 @@\n-eski\n+yeni\n"
    )
    assert cb.added_lines(diff) == [(6, "- **KIRICI:** x"), (7, "- y"), (22, "yeni")]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _guard(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--base", "main"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    snap = tmp_path / "tests" / "compat" / "snapshots"
    snap.mkdir(parents=True)
    (snap / "exit-codes.json").write_text('{"OK": 0}\n')
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "switch", "-q", "-c", "pr")
    return tmp_path


def test_end_to_end_in_a_git_repository(repo: Path) -> None:
    """Gerçek git geçmişinde: işaretsiz anlık görüntü değişikliği CI'ı kırar, işaret geçirir."""
    (repo / "tests/compat/snapshots/exit-codes.json").write_text("{}\n")  # OK silindi
    _git(repo, "commit", "-qam", "anlık görüntü")
    r = _guard(repo)
    assert r.returncode == 1 and "exit-codes.json" in r.stdout

    text = CHANGELOG.replace("- bir şey\n", "- bir şey\n- eski sürüm notu\n")
    (repo / "CHANGELOG.md").write_text(text.replace("- eski\n", "- eski **KIRICI**\n"))
    _git(repo, "commit", "-qam", "yanlış bölüm")
    assert _guard(repo).returncode == 1  # KIRICI eski sürüm bölümünde: sayılmaz

    text = text.replace("- bir şey\n", "- bir şey\n- **KIRICI:** çıkış kodu OK silindi\n")
    (repo / "CHANGELOG.md").write_text(text)
    _git(repo, "commit", "-qam", "işaret")
    r = _guard(repo)
    assert r.returncode == 0, r.stdout


def test_end_to_end_without_snapshot_change(repo: Path) -> None:
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "docs")
    r = _guard(repo)
    assert r.returncode == 0 and "değişmedi" in r.stdout
