"""Kurulan araçların sürümünü orbis'in kendi sağlık denetimiyle doğrular (sürüm kayması bekçisi).

    uv run python scripts/ci/check_tool_versions.py httpx=1.13.0 dnsx=1.3.1 nuclei=3.11.1 ffuf=2.3.0

Her araç için manifesti yükler ve ``check_tool``'u çağırır. Çalıştırılabilir dosya,
``ORBIS_TOOLS_<ARAÇ>_EXECUTABLE`` ortam değişkeninden (orbis yapılandırmasıyla aynı) gelir.
Araç bulunamazsa, sağlık ``fail``/``miss`` ise, sürüm desteklenen aralık dışındaysa ya da okunan
sürüm beklenenden farklıysa çıkış 1; sürümle ilgisiz uyarılar (ör. wordlist yok) yalnızca yazılır. ProjectDiscovery
araçlarının sürümü ikilinin Go yapı bilgisinden okunur; araç çalıştırılmaz.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from orbis.plugins.health import check_tool
from orbis.plugins.manifest import load_manifest

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = {
    path.parent.name.removeprefix("orbis_"): path
    for path in [
        *ROOT.glob("src/orbis/adapters/*/manifest.yaml"),
        *ROOT.glob("plugins/*/src/*/manifest.yaml"),
    ]
}


async def check(tool: str, expected: str) -> bool:
    manifest = load_manifest(MANIFESTS[tool])
    exe = os.environ.get(f"ORBIS_TOOLS_{tool.upper()}_EXECUTABLE")
    report = await check_tool(manifest, executable=exe)
    # Bekçi araç kimliği ve sürüm içindir: kurulu, desteklenen aralıkta, sürüm sabitle aynı.
    # Sürümle ilgisiz uyarılar (ör. wordlist yok) bilgi olarak yazılır, adımı düşürmez.
    ok = (
        report.found
        and report.status.value in ("ok", "warn")
        and report.supported is True
        and report.version == expected
    )
    mark = "ok " if ok else "HATA"
    print(
        f"{mark} {tool}: beklenen {expected}, okunan {report.version} "
        f"({report.status.value}: {report.message}; {report.executable})"
    )
    for note in report.notes:
        print(f"     {note}")
    return ok


async def main(pairs: list[str]) -> int:
    results = [await check(*pair.split("=", 1)) for pair in pairs]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
