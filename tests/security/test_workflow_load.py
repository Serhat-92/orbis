"""Workflow dosyaları güvenilmeyen girdidir (spec 11.4, 13.2 T7): yükleme düzeyi korumalar."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from orbis.workflow import loader
from orbis.workflow.loader import WorkflowError, load_workflow, parse_workflow

BASE = (
    "id: a\nname: b\nversion: 1\nsteps:\n  - id: x\n    uses: nmap\n    with: {targets: 10.0.0.1}\n"
)


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("a: &x [1, 2]\nb: *x\n", "takma ad"),
        ("x: !!python/object/apply:os.system ['id']\n", "etiket"),
        ("x: !!python/name:os.system\n", "etiket"),
        ("x: !custom 1\n", "etiket"),
        ("x: " + "[" * 40 + "]" * 40 + "\n", "iç içe"),
        ("- just a list\n", "eşleme"),
        ("a: [unclosed\n", "ayrıştırılamadı"),
    ],
)
def test_unsafe_or_malformed_yaml_rejected(text: str, needle: str) -> None:
    with pytest.raises(WorkflowError) as e:
        parse_workflow(text)
    assert e.value.code == "E7010" and needle in e.value.issues[0].message


def test_billion_laughs_rejected_before_expansion() -> None:
    lol = "a: &a [x, x, x, x, x, x, x, x, x]\n" + "".join(
        f"{c}: &{c} [*{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}, *{p}]\n"
        for p, c in zip("abcdefgh", "bcdefghi", strict=True)
    )
    with pytest.raises(WorkflowError, match="takma ad"):
        parse_workflow(lol)


def test_size_limit(tmp_path: Path) -> None:
    big = tmp_path / "big.yaml"
    big.write_text(BASE + "# " + "x" * loader.MAX_BYTES + "\n")
    with pytest.raises(WorkflowError, match="KiB"):
        load_workflow(big)
    with pytest.raises(WorkflowError, match="KiB"):
        parse_workflow(big.read_text())
    with pytest.raises(WorkflowError, match="bulunamadı"):
        load_workflow(tmp_path / "missing.yaml")


def test_base_is_fine() -> None:
    assert parse_workflow(BASE).steps[0].uses == "nmap"


def test_workflow_package_never_touches_execution() -> None:
    """Workflow motoru süreç başlatamaz: her görev ScanService (kapsam + önizleme) üzerinden
    çalışacak. Bu paket execution katmanını, subprocess'i veya os.system'i içe aktaramaz."""
    pkg = Path(loader.__file__).parent
    banned = ("orbis.execution", "subprocess", "asyncio.subprocess", "os.system")
    for path in pkg.glob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                assert not name.startswith(banned), f"{path.name}: {name}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in ("eval", "exec", "compile", "__import__"), path.name
