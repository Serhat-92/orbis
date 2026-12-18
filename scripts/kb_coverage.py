"""KB kapsam raporu (Faz 7 dal 4): çekirdek araçların desteklenen parametreleri için tr+en girdi.

    python scripts/kb_coverage.py            # Markdown tablo ve eksikler
    python scripts/kb_coverage.py --json     # makine okur
    python scripts/kb_coverage.py --check nmap httpx   # eksik varsa 1 ile çık

Ölçüt ve "desteklenen" tanımı: docs/stability.md, src/orbis/knowledge/coverage.py.
"""

from __future__ import annotations

import argparse
import json
import sys

from orbis.knowledge.coverage import CORE_TOOLS, report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", nargs="*", metavar="ARAÇ", help="bu araçlar eksiksiz olmalı")
    args = ap.parse_args()
    rows = report(CORE_TOOLS)
    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2, ensure_ascii=False))
    else:
        print(
            "| Araç | Gerekli (profil + eklenen + yasak) | İzin verilen yaygın | Girdi | "
            "Eksik | en eksik | Yasak, nedensiz | Doğrulanmadı / işaretsiz | Araç en | Tam |"
        )
        print("|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            print(
                f"| {r.tool} | {len(r.required)} ({len(r.profile)} + {len(r.added)} + "
                f"{len(r.forbidden)}) | {len(r.raw_documented)} | {len(r.documented)} | "
                f"{len(r.missing)} | {len(r.missing_en)} | {len(r.missing_reason)} | "
                f"{len(r.unverified)} / {len(r.unmarked)} | {'✔' if r.tool_en else '—'} | "
                f"{'✔' if r.complete else '—'} |"
            )
        for r in rows:
            if r.missing:
                print(f"\n{r.tool} eksik girdiler: {' '.join(sorted(r.missing))}")
    if args.check is not None:
        wanted = set(args.check or CORE_TOOLS)
        bad = [r.tool for r in rows if r.tool in wanted and not r.complete]
        if bad:
            print(f"\neksik: {', '.join(bad)}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
