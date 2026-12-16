"""Faz 6 / faz-6/sdk: ``orbis.sdk`` yüzeyi ve plugin sözleşme testleri.

Kabul ölçütü (docs/plans/faz-6.md §2 sdk): WhatWeb'in SDK ile yeniden ifadesi sözleşme
testlerinden geçer; her kural için kasıtlı bozulmuş bir örnek plugin yakalanır.
"""

from __future__ import annotations

import ast
import json
import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis import sdk
from orbis.adapters.base import Adapter, ScanRequest
from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.exceptions import InputError
from orbis.knowledge.service import KnowledgeService
from orbis.plugins.api import PLUGIN_API
from orbis.plugins.manager import PluginRegistry, PluginStatus
from orbis.sdk.testing import RULES, ContractReport, Status, check_plugin, unload_modules

SAMPLE = Path(__file__).parents[1] / "fixtures" / "plugins" / "orbis-sdk-whatweb"
PKG = "orbis_sdk_whatweb"


@pytest.fixture(autouse=True)
def _forget_sample() -> Iterator[None]:
    yield
    unload_modules(PKG)


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """Örnek plugin'in yazılabilir kopyası (bozulmuş varyantlar için)."""
    dst = tmp_path / "orbis-sdk-whatweb"
    shutil.copytree(SAMPLE, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def by_rule(report: ContractReport) -> dict[str, Status]:
    return {r.rule: r.status for r in report.results}


# ------------------------------------------------------------------ SDK yüzeyi
def test_sdk_version_follows_plugin_api() -> None:
    assert sdk.SDK_VERSION == PLUGIN_API
    assert set(sdk.__all__) <= set(dir(sdk))
    for name in ("BaseAdapter", "BaseParser", "CommandSpec", "ScanRequest", "Observation"):
        assert name in sdk.__all__


def test_sample_plugin_imports_only_sdk() -> None:
    """Mimari: örnek plugin çekirdeğe yalnızca ``orbis.sdk`` üzerinden bağlıdır."""
    for path in (SAMPLE / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                assert not node.module.startswith("orbis.") or node.module == "orbis.sdk", path
            if isinstance(node, ast.Import):
                assert all(not a.name.startswith("orbis") for a in node.names), path


# ------------------------------------------------------------------ örnek plugin geçer
def test_sample_plugin_passes_every_rule() -> None:
    report = check_plugin(SAMPLE)
    assert report.ok, [(r.rule, r.detail) for r in report.results if r.status is not Status.PASS]
    assert by_rule(report) == dict.fromkeys(RULES, Status.PASS)
    assert report.plugin_id == "sdkweb"
    assert report.golden_written == []


def test_sample_adapter_behaves_like_core_whatweb() -> None:
    report = check_plugin(SAMPLE)  # paketi içe aktarır (sys.path düzeni check_plugin'de)
    assert report.ok
    from importlib import import_module

    adapter_cls = import_module(f"{PKG}.adapter").SdkWebAdapter
    adapter = adapter_cls(knowledge=KnowledgeService())
    assert isinstance(adapter, Adapter)
    spec = adapter.build(ScanRequest(("http://192.0.2.10:8080/",)), Path("/ws/scans/0001"))
    assert spec.argv == (
        "whatweb",
        "-a",
        "1",
        "--color=never",
        "--no-errors",
        "--follow-redirect=never",
        "--log-json=/ws/scans/0001/raw.json",
        "--",
        "http://192.0.2.10:8080/",
    )
    assert spec.outputs[0].parser == "sdkweb_json@1"
    claims = adapter.coverage(spec)
    assert [c.check for c in claims] == ["web_tech"]
    # Çıktı bayrağı (--log-json=…) coverage alanına girmez: neyin kontrol edildiğini değiştirmez
    assert claims[0].domain == "args:-a --color=never --no-errors --follow-redirect=never"
    with pytest.raises(InputError):
        adapter.build(ScanRequest(("-oX/tmp/pwn",)), Path("/ws"))
    assert all(e.summary != "açıklama yok" for e in adapter.explain(spec))


def test_registry_loads_sdk_plugin_and_its_parser(isolated_home: Path) -> None:
    """Çekirdekte değişiklik olmadan: ``plugin dev`` yolu SDK plugin'ini ve parser'ını yükler."""
    from orbis.core.config import Config
    from orbis.parsers.base import get_parser
    from orbis.plugins.trust import TrustStore

    config = Config()
    TrustStore(config).add_dev(SAMPLE)
    reg = PluginRegistry(config=config, entry_point_loader=list)
    info = reg.plugins["sdkweb"]
    assert info.status is PluginStatus.LOADED, info.error
    assert get_parser("sdkweb_json@1").ref == "sdkweb_json@1"
    kb = reg.knowledge
    assert kb.param("sdkweb", "--no-errors") is not None


# ------------------------------------------------------------------ bozulmuş varyantlar
def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, (path, old)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _adapter_body(code: str) -> Callable[[Path], None]:
    """``SdkWebAdapter`` sınıfının sonuna yöntem ekler."""

    def mutate(root: Path) -> None:
        path = root / "src" / PKG / "adapter.py"
        path.write_text(path.read_text(encoding="utf-8") + code, encoding="utf-8")

    return mutate


def _manifest(old: str, new: str) -> Callable[[Path], None]:
    return lambda root: _edit(root / "src" / PKG / "manifest.yaml", old, new)


def _remove(rel: str) -> Callable[[Path], None]:
    def mutate(root: Path) -> None:
        target = root / rel
        shutil.rmtree(target) if target.is_dir() else target.unlink()

    return mutate


def _no_entry_points(root: Path) -> None:
    _edit(root / "pyproject.toml", '[project.entry-points."orbis.plugins"]\n', "")
    _edit(root / "pyproject.toml", 'sdkweb = "orbis_sdk_whatweb.adapter:SdkWebAdapter"\n', "")


def _internal_import(root: Path) -> None:
    path = root / "src" / PKG / "adapter.py"
    _edit(
        path, "from .parser", "from orbis.core.models.enums import Risk  # noqa: F401\nfrom .parser"
    )


def _wrong_id(root: Path) -> None:
    _edit(root / "src" / PKG / "adapter.py", 'id = "sdkweb"', 'id = "başka"')


def _tamper_golden(root: Path) -> None:
    golden = root / "tests" / "golden" / "sdkweb_json@1" / "0.6" / "basic.json"
    data = json.loads(golden.read_text(encoding="utf-8"))
    data["observations"].pop()
    golden.write_text(json.dumps(data), encoding="utf-8")


BROKEN: dict[str, tuple[str, Callable[[Path], None]]] = {
    "no-entry-point": ("SDK001", _no_entry_points),
    "plugin-api-2": ("SDK002", _manifest('plugin_api: "1"', 'plugin_api: "2"')),
    "internal-import": ("SDK003", _internal_import),
    "id-mismatch": ("SDK004", _wrong_id),
    "import-crash": ("SDK004", _adapter_body("\nraise SystemExit(3)\n")),
    "spawns-process": (
        "SDK005",
        _adapter_body(
            "\n    def tool_args(self, request, targets):\n"
            "        import subprocess\n"
            "        subprocess.run(['whatweb', '--version'])\n"
            "        return []\n"
        ),
    ),
    "network": (
        "SDK005",
        _adapter_body(
            "\n    def tool_args(self, request, targets):\n"
            "        import socket\n"
            "        socket.getaddrinfo('example.com', 80)\n"
            "        return []\n"
        ),
    ),
    "nondeterministic": (
        "SDK005",
        _adapter_body(
            "\n    def tool_args(self, request, targets):\n"
            "        import time\n"
            "        return ['--user-agent', str(time.perf_counter_ns())]\n"
        ),
    ),
    "writes-workdir": (
        "SDK005",
        _adapter_body(
            "\n    def build(self, request, workdir):\n"
            "        (workdir / 'raw.json').write_text('[]')\n"
            "        return super().build(request, workdir)\n"
        ),
    ),
    "shell": (
        "SDK006",
        _adapter_body(
            "\n    def build(self, request, workdir):\n"
            "        import dataclasses\n"
            "        spec = super().build(request, workdir)\n"
            "        return dataclasses.replace(spec, argv=('sh', '-c', ' '.join(spec.argv)))\n"
        ),
    ),
    "no-target-validation": (
        "SDK007",
        _adapter_body(
            "\n    def build(self, request, workdir):\n"
            "        import dataclasses\n"
            "        from orbis.sdk import ScanRequest\n"
            "        safe = ScanRequest(('http://192.0.2.10/',), request.profile, request.options)\n"
            "        spec = super().build(safe, workdir)\n"
            "        raw = tuple(request.targets)\n"
            "        return dataclasses.replace(spec, argv=(*spec.argv[:-1], *raw), targets=raw)\n"
        ),
    ),
    "no-forbidden-flags": (
        "SDK008",
        lambda root: _edit(
            root / "src" / PKG / "manifest.yaml",
            root.joinpath("src", PKG, "manifest.yaml")
            .read_text(encoding="utf-8")
            .split("forbidden_raw_flags:")[1]
            .split("\n\noutput:")[0],
            " []",
        ),
    ),
    "forbidden-flag-in-profile": (
        "SDK008",
        _manifest('args: ["-a", "3"]', 'args: ["-a", "3", "--plugins", "x"]'),
    ),
    "targets-as-options": (
        "SDK009",
        _adapter_body(
            "\n    def target_args(self, targets):\n        return [t.value for t in targets]\n"
        ),
    ),
    "no-coverage-claims": (
        "SDK010",
        _adapter_body("\n    def coverage(self, spec):\n        return []\n"),
    ),
    "no-coverage-declared": ("SDK010", _manifest("coverage:\n  - check: web_tech\n", "")),
    "kb-param-missing": ("SDK011", _remove(f"src/{PKG}/knowledge/params/no-errors.yaml")),
    "kb-tool-missing": ("SDK011", _remove(f"src/{PKG}/knowledge/tool.yaml")),
    "parser-not-shipped": ("SDK012", _adapter_body("\n    parsers = ()\n")),
    "parser-unknown": (
        "SDK012",
        _manifest("parser: sdkweb_json@1", "parser: yok_json@1"),
    ),
    "no-fixtures": ("SDK013", _remove("tests/fixtures")),
    "meta-missing": ("SDK013", _remove("tests/fixtures/0.6/basic.meta.yaml")),
    "golden-missing": ("SDK014", _remove("tests/golden/sdkweb_json@1/0.5/basic.json")),
    "golden-drift": ("SDK014", _tamper_golden),
    "not-serializable": (
        "SDK015",
        _adapter_body(
            "\n    def build(self, request, workdir):\n"
            "        import dataclasses\n"
            "        spec = super().build(request, workdir)\n"
            "        return dataclasses.replace(spec, ports=frozenset({'80'}))\n"
        ),
    ),
}


def test_every_rule_has_a_broken_sample() -> None:
    assert {rule for rule, _m in BROKEN.values()} == set(RULES)


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_broken_plugin_is_caught(case: str, plugin: Path) -> None:
    rule, mutate = BROKEN[case]
    mutate(plugin)
    report = check_plugin(plugin)
    assert not report.ok
    status = by_rule(report)
    assert status.get(rule) is Status.FAIL, [(r.rule, r.status, r.detail) for r in report.results]


def test_single_tool_version_is_a_warning(plugin: Path) -> None:
    for rel in ("tests/fixtures/0.5", "tests/golden/sdkweb_json@1/0.5"):
        shutil.rmtree(plugin / rel)
    report = check_plugin(plugin)
    assert report.ok
    assert by_rule(report)["SDK013"] is Status.WARN


def test_verified_mode_turns_warnings_into_failures(plugin: Path) -> None:
    for rel in ("tests/fixtures/0.5", "tests/golden/sdkweb_json@1/0.5"):
        shutil.rmtree(plugin / rel)
    report = check_plugin(plugin, verified=True)
    assert not report.ok
    result = next(r for r in report.results if r.rule == "SDK013")
    assert result.status is Status.FAIL and "verified" in result.detail
    assert check_plugin(SAMPLE, verified=True).ok


def test_update_golden_writes_missing_files(plugin: Path) -> None:
    shutil.rmtree(plugin / "tests" / "golden")
    first = check_plugin(plugin, update_golden=True)
    assert len(first.golden_written) == 5
    second = check_plugin(plugin)
    assert second.ok and second.golden_written == []
    for rel in second_goldens(plugin):
        assert (SAMPLE / rel).read_bytes() == (plugin / rel).read_bytes()


def second_goldens(root: Path) -> list[Path]:
    return [p.relative_to(root) for p in (root / "tests" / "golden").rglob("*.json")]


def test_build_guard_does_not_leak(plugin: Path) -> None:
    """Sözleşme denetimi süreç/ağ yamalarını geri alır."""
    import socket

    before = socket.getaddrinfo
    BROKEN["network"][1](plugin)
    check_plugin(plugin)
    assert socket.getaddrinfo is before


# ------------------------------------------------------------------ CLI ve pytest eklentisi
def _run(*args: str) -> tuple[int, str]:
    STATE._app = None
    STATE.workspace = None
    r = CliRunner().invoke(cli, list(args), catch_exceptions=False)
    return r.exit_code, r.output


def test_cli_plugin_test(isolated_home: Path, plugin: Path) -> None:
    code, out = _run("plugin", "test", str(SAMPLE))
    assert code == 0, out
    assert "SDK014" in out and "Sözleşme testleri geçti" in out

    code, out = _run("--json", "plugin", "test", str(SAMPLE))
    data = json.loads(out)
    assert code == 0 and data["ok"] and data["plugin_id"] == "sdkweb"
    assert [r["rule"] for r in data["results"]] == list(RULES)

    _remove("tests/golden")(plugin)
    code, out = _run("plugin", "test", str(plugin))
    assert code == 1 and "SDK014" in out and "1 kural başarısız" in out
    code, out = _run("plugin", "test", str(plugin), "--update-golden")
    assert code == 0 and "Golden yazıldı" in out
    code, out = _run("plugin", "test", str(plugin), "--verified")
    assert code == 0, out
    shutil.rmtree(plugin / "tests" / "fixtures" / "0.5")
    code, out = _run("plugin", "test", str(plugin), "--verified")
    assert code == 1 and "SDK013" in out

    with pytest.raises(InputError, match="E1011"):
        _run("plugin", "test", str(isolated_home))


def test_pytest_plugin_reports_rule_per_item(plugin: Path) -> None:
    outcomes: dict[str, str] = {}

    class Collect:
        def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
            if report.when == "call" or report.outcome != "passed":
                outcomes[report.nodeid.rsplit("::", 1)[-1]] = report.outcome

    _remove("tests/fixtures/0.6/basic.meta.yaml")(plugin)
    args = [str(plugin), "-p", "orbis.sdk.pytest_plugin", "-q", "-p", "no:cacheprovider"]
    args += ["--rootdir", str(plugin), "-c", os.devnull, "-W", "ignore::DeprecationWarning"]
    code = pytest.main(args, plugins=[Collect()])
    assert code == pytest.ExitCode.TESTS_FAILED
    assert set(outcomes) == set(RULES)
    assert outcomes["SDK013"] == "failed"
    assert outcomes["SDK001"] == outcomes["SDK014"] == "passed"


def test_plugin_may_reuse_a_core_parser(plugin: Path) -> None:
    _manifest("parser: sdkweb_json@1", "parser: whatweb_json@1")(plugin)
    _adapter_body("\n    parsers = ()\n")(plugin)
    result = next(r for r in check_plugin(plugin).results if r.rule == "SDK012")
    assert result.status is Status.PASS and "whatweb_json@1" in result.detail
