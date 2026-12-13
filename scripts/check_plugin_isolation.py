"""Plugin PR'larının çekirdeğe dokunmadığını denetler (Faz 6, 16.3: "çekirdek kaynak kodunu
değiştirmeden yeni bir araç adaptörü").

Bir değişiklik kümesi hem ``plugins/`` hem ``src/orbis/`` altına dokunuyorsa başarısız olur:
plugin'in ihtiyaç duyduğu çekirdek değişikliği ayrı bir PR olarak gelmelidir (önce birleşir).

    python scripts/check_plugin_isolation.py --base origin/main
"""

from __future__ import annotations

import argparse
import subprocess

PLUGIN_PREFIX = "plugins/"
CORE_PREFIX = "src/orbis/"


def violations(paths: list[str]) -> list[str]:
    """Plugin ve çekirdek birlikte değiştiyse çekirdek yolları; aksi hâlde boş liste."""
    plugin = [p for p in paths if p.startswith(PLUGIN_PREFIX)]
    core = [p for p in paths if p.startswith(CORE_PREFIX)]
    return sorted(core) if plugin and core else []


def changed(base: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="karşılaştırılacak dal, ör. origin/main")
    args = ap.parse_args()
    paths = changed(args.base)
    bad = violations(paths)
    plugins = sorted({p.split("/")[1] for p in paths if p.startswith(PLUGIN_PREFIX)})
    if bad:
        print("Plugin değişikliği çekirdeğe de dokunuyor; çekirdek ekini ayrı bir PR yapın:")
        for path in bad:
            print(f"  {path}")
        return 1
    if plugins:
        print(f"Çekirdeğe dokunulmadı; değişen plugin'ler: {', '.join(plugins)}")
    else:
        print("Plugin değişikliği yok.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
