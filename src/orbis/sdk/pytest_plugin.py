"""pytest eklentisi: SDK sözleşme testleri, her kural ayrı bir test öğesi olarak.

Kullanım (plugin deposunun kökünde)::

    pytest -p orbis.sdk.pytest_plugin

``pyproject.toml``'unda ``orbis.plugins`` entry point'i olan her dizin toplanır ve
``SDK001`` … ``SDK014`` kuralları ayrı test öğeleri olur. ``--orbis-update-golden`` golden
dosyalarını yeniden yazar. Uyarılar (ör. tek araç sürümü) testi geçirir, rapora yazılır.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from orbis.plugins.manager import ENTRY_POINT_GROUP
from orbis.sdk.testing import RULES, ContractReport, RuleResult, Status, check_plugin


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--orbis-update-golden",
        action="store_true",
        default=False,
        help="orbis plugin golden dosyalarını parser çıktısıyla yeniden yaz",
    )
    parser.addoption(
        "--orbis-verified",
        action="store_true",
        default=False,
        help="orbis verified kabul kriterleri: uyarılar da başarısızlıktır",
    )


def pytest_collect_file(parent: pytest.Collector, file_path: Path) -> pytest.Collector | None:
    if file_path.name != "pyproject.toml":
        return None
    try:
        data = tomllib.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    if not data.get("project", {}).get("entry-points", {}).get(ENTRY_POINT_GROUP):
        return None
    return PluginContract.from_parent(parent, path=file_path)


class PluginContract(pytest.File):
    """Bir plugin dizini; sözleşme bir kez çalışır, sonuçlar kural kural raporlanır."""

    _report: ContractReport | None = None

    def report(self) -> ContractReport:
        if self._report is None:
            update = bool(self.config.getoption("--orbis-update-golden", default=False))
            verified = bool(self.config.getoption("--orbis-verified", default=False))
            self._report = check_plugin(self.path.parent, update_golden=update, verified=verified)
        return self._report

    def collect(self) -> Iterator[pytest.Item]:
        for rule in RULES:
            yield ContractItem.from_parent(self, name=rule)


class ContractItem(pytest.Item):
    def runtest(self) -> None:
        if not isinstance(self.parent, PluginContract):  # pragma: no cover
            raise TypeError(self.parent)
        report = self.parent.report()
        result = next((r for r in report.results if r.rule == self.name), None)
        if result is None:
            pytest.skip("önceki bir kural başarısız olduğu için çalışmadı")
        if result.status is Status.FAIL:
            raise ContractFailure(result)
        if result.status is Status.WARN:
            self.add_report_section("call", "warning", result.detail)

    def repr_failure(self, excinfo: Any, style: Any = None) -> str:
        if isinstance(excinfo.value, ContractFailure):
            r = excinfo.value.result
            return f"{r.rule} {r.title}: {r.detail}"
        return str(super().repr_failure(excinfo))

    def reportinfo(self) -> tuple[Path, int | None, str]:
        return self.path, None, f"orbis plugin contract {self.name}"


class ContractFailure(Exception):
    def __init__(self, result: RuleResult) -> None:
        super().__init__(result.detail)
        self.result = result
