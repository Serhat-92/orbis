"""Modül grubu bazında test kapsamı eşikleri (spec 17.8).

Kullanım:
    pytest --cov --cov-report=json
    python scripts/coverage_gate.py coverage.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# (grup adı, yol önekleri, asgari yüzde)
GATES: list[tuple[str, tuple[str, ...], float]] = [
    (
        "çekirdek (core, scope, execution, normalize, intelligence, workflow)",
        (
            "orbis/core/",
            "orbis/scope/",
            "orbis/execution/",
            "orbis/normalize/",
            "orbis/intelligence/",
            "orbis/workflow/",
        ),
        85.0,
    ),
    ("parser'lar", ("orbis/parsers/",), 90.0),
    ("güvenlik ve depolama", ("orbis/security/", "orbis/storage/", "orbis/workspace/"), 85.0),
]


def main(path: str) -> int:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    files = data["files"]
    failed = False
    for name, prefixes, minimum in GATES:
        stmts = missing = 0
        for fname, info in files.items():
            norm = fname.replace("\\", "/")
            if any(p in norm for p in prefixes):
                stmts += info["summary"]["num_statements"]
                missing += info["summary"]["missing_lines"]
        pct = 100.0 * (stmts - missing) / stmts if stmts else 100.0
        ok = pct >= minimum
        failed |= not ok
        print(f"{'✔' if ok else '✖'} {name}: %{pct:.1f} (eşik %{minimum:.0f})")
    total = data["totals"]["percent_covered"]
    print(f"  genel: %{total:.1f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "coverage.json"))
