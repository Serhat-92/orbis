"""Faz 6 / faz-6/template-docs: plugin şablonu, rehber ve rehber yürüyüşü.

Uçtan uca yürüyüş (temiz sanal ortam + yalnızca wheel) CI'daki ``guide-walk`` işinde çalışır;
burada şablonun kendisi, yeniden adlandırma ve yürüyüş betiğinin güvenlik denetimleri sınanır.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from orbis.sdk.testing import RULES, Status, check_plugin, unload_modules

REPO = Path(__file__).parents[2]
TEMPLATE = REPO / "templates" / "plugin"
GUIDE = REPO / "docs" / "plugin-guide"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _forget_plugins() -> Iterator[None]:
    yield
    for name in ("orbis_mytool", "orbis_acmescan", "orbis_acme_scan"):
        unload_modules(name)


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    dst = tmp_path / "orbis-plugin"
    shutil.copytree(TEMPLATE, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


# ------------------------------------------------------------------ şablon
def test_template_passes_verified_contract() -> None:
    report = check_plugin(TEMPLATE, verified=True)
    assert report.ok, [(r.rule, r.detail) for r in report.results if r.status is not Status.PASS]
    assert {r.rule for r in report.results} == set(RULES)
    assert report.plugin_id == "mytool"


@pytest.mark.parametrize(
    ("name", "dist", "cls"),
    [("acmescan", "orbis-acmescan", "Acmescan"), ("acme_scan", "orbis-acme-scan", "AcmeScan")],
)
def test_renamed_copy_passes(copy: Path, name: str, dist: str, cls: str) -> None:
    """Kabul: kopyalanıp adı değiştirildiğinde testleri geçer."""
    rename = load(copy / "rename.py", "plugin_rename")
    rename.rename(copy, name)
    # rename.py'nin içe aktarılması __pycache__ bırakabilir (bytecode yazımı açıksa)
    files = [p for p in copy.rglob("*") if "__pycache__" not in p.parts]
    leftovers = [
        str(p.relative_to(copy))
        for p in files
        if "mytool" in p.name.lower()
        or (p.is_file() and p.name != "rename.py" and re.search("mytool", p.read_text(), re.I))
    ]
    assert leftovers == []
    assert f'name = "{dist}"' in (copy / "pyproject.toml").read_text()
    assert f"class {cls}Adapter" in (copy / "src" / f"orbis_{name}" / "adapter.py").read_text()
    assert (copy / "tests" / "fake_tool" / name).is_file()
    report = check_plugin(copy, verified=True)
    assert report.ok, [(r.rule, r.detail) for r in report.results if r.status is not Status.PASS]
    assert report.plugin_id == name


@pytest.mark.parametrize("bad", ["Acme", "a", "acme-scan", "mytool", "x" * 40, "../etc"])
def test_rename_rejects_bad_names(copy: Path, bad: str) -> None:
    rename = load(copy / "rename.py", "plugin_rename")
    with pytest.raises(ValueError):
        rename.rename(copy, bad)
    assert (copy / "src" / "orbis_mytool").is_dir()  # hiçbir şey değişmedi


def test_template_fake_tool_never_touches_network() -> None:
    source = (TEMPLATE / "tests" / "fake_tool" / "mytool").read_text()
    imports = set(re.findall(r"^import (\w+)", source, re.M))
    assert imports <= {"json", "sys"}


def test_template_only_imports_sdk() -> None:
    for path in (TEMPLATE / "src").rglob("*.py"):
        for module in re.findall(r"^(?:from|import) (orbis[\w.]*)", path.read_text(), re.M):
            assert module == "orbis.sdk" or not module.startswith("orbis."), (path, module)


# ------------------------------------------------------------------ rehber yürüyüşü
@pytest.fixture(scope="module")
def walk() -> ModuleType:
    return load(REPO / "scripts" / "guide_walk.py", "guide_walk")


def test_guide_has_walk_blocks(walk: ModuleType) -> None:
    blocks = walk.walk_blocks((GUIDE / "01-baslangic.md").read_text())
    text = "\n".join(blocks)
    assert len(blocks) >= 3
    for step in (
        'cp -r "$ORBIS_TEMPLATE"',
        "python rename.py",
        "orbis plugin test . --verified",
        "orbis plugin install",
        "orbis scan run",
    ):
        assert step in text, step
    # Tarama yalnızca sahte araçla: gerçek araç yürüyüşte hiç çalışmaz
    assert "ORBIS_TOOLS_ACMESCAN_EXECUTABLE" in text and "fake_tool" in text


@pytest.mark.parametrize(
    "target",
    [
        "http://192.0.2.10/",
        "https://example.com/",
        "http://127.0.0.10:80/",
        "10.0.0.1",
        "127.0.0.100",
        "http://127.0.0.1.example.com/",
    ],
)
def test_walk_refuses_non_lab_targets(walk: ModuleType, target: str) -> None:
    md = f"<!-- guide-walk -->\n```bash\norbis scan run acmescan {target} --yes\n```\n"
    with pytest.raises(ValueError, match="lab dışı"):
        walk.walk_blocks(md)


def test_walk_marker_must_precede_bash_block(walk: ModuleType) -> None:
    with pytest.raises(ValueError):
        walk.walk_blocks("<!-- guide-walk -->\nmetin\n```bash\necho\n```\n")


# ------------------------------------------------------------------ belgeler
def _links(path: Path) -> list[str]:
    return re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", path.read_text())


@pytest.mark.parametrize("page", sorted(p.name for p in GUIDE.glob("*.md")))
def test_guide_links_resolve(page: str) -> None:
    path = GUIDE / page
    for link in _links(path):
        if link.startswith(("http://", "https://")):
            continue
        assert (path.parent / link).exists(), f"{page}: {link}"


def test_guide_index_lists_every_page() -> None:
    index = (GUIDE / "README.md").read_text()
    for page in GUIDE.glob("[0-9]*.md"):
        assert f"({page.name})" in index, page.name


def test_verified_registry_comment_points_to_criteria() -> None:
    text = (REPO / "src" / "orbis" / "plugins" / "data" / "verified.yaml").read_text()
    assert "docs/plugin-guide/10-verified.md" in text
