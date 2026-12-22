"""scripts/check_breaking.py: CHANGELOG parçaları ve KIRICI bekçisi (changelog.d/README.md)."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "check_breaking.py"
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("check_breaking", SCRIPT)
assert spec is not None and spec.loader is not None
cb = importlib.util.module_from_spec(spec)
sys.modules["check_breaking"] = cb
spec.loader.exec_module(cb)

SNAP = "tests/compat/snapshots/sdk-surface.json"
BREAKING = {"changelog.d/120.breaking.md": "- **KIRICI:** `x` kaldırıldı.\n"}
FIXED = {"changelog.d/120.fixed.md": "- düzeltme\n"}


def test_snapshot_change_without_kirici_fragment_fails() -> None:
    out = cb.problems([SNAP, "changelog.d/120.fixed.md"], FIXED, "fix/x")
    assert out and "sdk-surface.json" in out[0] + out[1]
    assert any("KIRICI" in line for line in out)


def test_snapshot_change_with_kirici_fragment_passes() -> None:
    assert cb.problems([SNAP, *BREAKING], BREAKING, "fix/x") == []


def test_only_addition_is_written_in_a_non_breaking_fragment() -> None:
    frag = {"changelog.d/121.changed.md": "- KIRICI değil — yalnızca ekleme: yeni alan `y`.\n"}
    assert cb.problems([SNAP, *frag], frag, "feat/y") == []


def test_pr_must_not_touch_changelog_md() -> None:
    out = cb.problems(["CHANGELOG.md", *FIXED], FIXED, "fix/x")
    assert len(out) == 1 and "CHANGELOG.md'yi değiştirmez" in out[0]
    assert "changelog.d/" in out[0]


def test_pr_without_fragment_fails() -> None:
    out = cb.problems(["src/orbis/x.py"], {}, "fix/x")
    assert len(out) == 1 and "changelog.d/" in out[0]
    assert cb.problems(["README.md"], {}, "docs/x")  # belge PR'ı da parça ekler (docs türü)


def test_dependabot_needs_no_fragment() -> None:
    assert cb.problems(["uv.lock", "pyproject.toml"], {}, "dependabot/uv/textual-8.3.0") == []
    assert cb.problems([".github/workflows/ci.yml"], {}, "dependabot/github_actions/x") == []


def test_dependabot_still_cannot_change_a_snapshot_or_changelog_unmarked() -> None:
    assert cb.problems([SNAP], {}, "dependabot/uv/x")
    assert cb.problems(["CHANGELOG.md"], {}, "dependabot/uv/x")


def test_release_pr_may_build_changelog_but_must_leave_no_fragment() -> None:
    changed = ["CHANGELOG.md", "changelog.d/120.fixed.md", "pyproject.toml"]
    assert cb.problems(changed, {}, "release/1.0.0rc3", remaining=0) == []
    out = cb.problems(changed, {}, "release/1.0.0rc3", remaining=2)
    assert len(out) == 1 and "2 parça" in out[0]


@pytest.mark.parametrize(
    ("name", "text", "expect"),
    [
        ("120.feature.md", "- x\n", "bilinmeyen tür"),
        ("Büyük.fixed.md", "- x\n", "biçiminde olmalı"),
        ("120.fixed.md", "# konu\n\n", "metin boş"),
        ("120.breaking.md", "- alan silindi\n", "KIRICI"),
    ],
)
def test_invalid_fragments_fail(name: str, text: str, expect: str) -> None:
    out = cb.problems([f"changelog.d/{name}"], {f"changelog.d/{name}": text}, "fix/x")
    assert any(expect in line for line in out), out


def test_fragment_paths_ignore_readme_and_subdirectories() -> None:
    paths = ["changelog.d/README.md", "changelog.d/a/b.fixed.md", "changelog.d/1.fixed.md", "x.md"]
    assert cb.fragment_paths(paths) == ["changelog.d/1.fixed.md"]


# --- gerçek git deposunda uçtan uca ---------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _guard(repo: Path, head_ref: str = "fix/x") -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_HEAD_REF"}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--base", "main", "--head-ref", head_ref],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n### Added\n- a\n")
    (tmp_path / "changelog.d").mkdir()
    (tmp_path / "changelog.d" / "README.md").write_text("parçalar\n")
    (tmp_path / "changelog.d" / "eski.fixed.md").write_text("- **KIRICI** eski parça\n")
    snap = tmp_path / "tests" / "compat" / "snapshots"
    snap.mkdir(parents=True)
    (snap / "exit-codes.json").write_text('{"OK": 0}\n')
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "switch", "-q", "-c", "pr")
    return tmp_path


def test_end_to_end_snapshot_change_still_breaks_ci(repo: Path) -> None:
    """Bekçi zayıflamadı: anlık görüntü değişip bu PR'da KIRICI parçası yoksa CI kırılır."""
    (repo / "tests/compat/snapshots/exit-codes.json").write_text("{}\n")  # OK silindi
    _git(repo, "commit", "-qam", "anlık görüntü")
    r = _guard(repo)
    assert r.returncode == 1 and "exit-codes.json" in r.stdout

    # KIRICI içeren ama bu PR'dan önce var olan parça sayılmaz.
    (repo / "changelog.d" / "130.fixed.md").write_text("- düzeltme\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "işaretsiz parça")
    r = _guard(repo)
    assert r.returncode == 1 and "KIRICI" in r.stdout

    # CHANGELOG.md'ye yazılan KIRICI satırı artık sayılmaz; üstelik PR'ı durdurur.
    text = (repo / "CHANGELOG.md").read_text() + "- **KIRICI:** OK silindi\n"
    (repo / "CHANGELOG.md").write_text(text)
    _git(repo, "commit", "-qam", "eski yöntem")
    r = _guard(repo)
    assert r.returncode == 1 and "CHANGELOG.md'yi değiştirmez" in r.stdout
    _git(repo, "checkout", "-q", "main", "--", "CHANGELOG.md")
    _git(repo, "commit", "-qm", "geri al")

    (repo / "changelog.d" / "130.breaking.md").write_text("- **KIRICI:** çıkış kodu OK silindi\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "işaret")
    r = _guard(repo)
    assert r.returncode == 0, r.stdout


def test_end_to_end_docs_pr_with_fragment(repo: Path) -> None:
    (repo / "README.md").write_text("x\n")
    (repo / "changelog.d" / "readme.docs.md").write_text("- README eklendi\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "docs")
    r = _guard(repo)
    assert r.returncode == 0 and "1 parça" in r.stdout


def test_end_to_end_release_pr(repo: Path) -> None:
    (repo / "changelog.d" / "eski.fixed.md").unlink()
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "release")
    assert _guard(repo, "release/1.0.0").returncode == 0
    assert _guard(repo, "fix/x").returncode == 1  # aynı değişiklik sürüm dalı dışında yasak


def test_ci_runs_the_guard_in_a_required_job() -> None:
    """Yeni zorunlu kontrol adı yok: bekçi zorunlu ``test`` işinde, tam geçmişle çalışır."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    assert "breaking-guard" not in wf["jobs"]
    steps = wf["jobs"]["test"]["steps"]
    assert steps[0]["with"]["fetch-depth"] == 0
    guard = [s for s in steps if "check_breaking.py" in s.get("run", "")]
    assert len(guard) == 1 and guard[0]["if"] == "github.event_name == 'pull_request'"
