"""``aracim doctor``: araç varlığı ve sürüm kontrolleri (Faz 1 alt kümesi)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from aracim.core.exceptions import ToolNotFoundError
from aracim.execution.runner import ExecutionEngine
from aracim.plugins.manifest import Manifest, version_satisfies


@dataclass(frozen=True)
class HealthReport:
    tool_id: str
    executable: str
    found: bool
    version: str | None
    supported: bool | None
    message: str
    install_hints: dict[str, str]


async def check_tool(manifest: Manifest, engine: ExecutionEngine | None = None) -> HealthReport:
    engine = engine or ExecutionEngine()
    exe = manifest.tool.executable
    try:
        _rc, out = await engine.probe([exe, *manifest.tool.version_command])
    except ToolNotFoundError:
        return HealthReport(
            manifest.id, exe, False, None, None, "kurulu değil", manifest.tool.install_hints
        )
    m = re.search(manifest.tool.version_regex, out)
    if not m:
        return HealthReport(
            manifest.id,
            exe,
            True,
            None,
            None,
            "sürüm tespit edilemedi",
            manifest.tool.install_hints,
        )
    version = m.group(1)
    ok = version_satisfies(version, manifest.tool.supported_versions)
    msg = "hazır" if ok else f"desteklenmeyen sürüm (beklenen {manifest.tool.supported_versions})"
    return HealthReport(manifest.id, exe, True, version, ok, msg, manifest.tool.install_hints)
