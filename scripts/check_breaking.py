"""Kırıcı değişiklik bekçisi: uyumluluk anlık görüntüsünü değiştiren PR CHANGELOG'da işaretli mi?

    python scripts/check_breaking.py --base origin/main

``tests/compat/snapshots/`` altındaki bir dosya PR'da eklenir, değişir ya da silinirse,
``CHANGELOG.md``'nin ``[Unreleased]`` bölümüne bu PR'da eklenen satırlardan en az biri
``KIRICI`` içermelidir. Yalnızca ekleme yapan bir güncelleme de bunu açıkça yazar, ör. "KIRICI
değil — yalnızca ekleme: …". Hangi değişikliğin kırıcı olduğunu ``tests/compat`` testleri
söyler; bu betik yalnızca kaydın düşülmesini zorlar (bkz. docs/stability.md).
"""

from __future__ import annotations

import argparse
import re
import subprocess
from collections.abc import Iterable

SNAPSHOTS = "tests/compat/snapshots/"
CHANGELOG = "CHANGELOG.md"
MARK = "KIRICI"
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def snapshot_changes(paths: Iterable[str]) -> list[str]:
    return sorted(p for p in paths if p.startswith(SNAPSHOTS))


def unreleased_range(changelog: str) -> range:
    """``## [Unreleased]`` bölümünün satır aralığı (1'den başlayan, başlık hariç)."""
    lines = changelog.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("## [Unreleased]")), None)
    if start is None:
        return range(0)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")), len(lines))
    return range(start + 2, end + 1)


def added_lines(diff: str) -> list[tuple[int, str]]:
    """``git diff -U0`` çıktısından eklenen satırlar: (yeni dosyadaki satır no, metin)."""
    out: list[tuple[int, str]] = []
    line = 0
    for raw in diff.splitlines():
        m = HUNK.match(raw)
        if m:
            line = int(m.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            out.append((line, raw[1:]))
            line += 1
    return out


def problems(changed: list[str], added: list[tuple[int, str]], unreleased: range) -> list[str]:
    snaps = snapshot_changes(changed)
    if not snaps:
        return []
    if any(MARK in text for no, text in added if no in unreleased):
        return []
    return [
        "Uyumluluk anlık görüntüsü değişti: " + ", ".join(snaps),
        f"CHANGELOG.md [Unreleased] bölümüne bu PR'da '{MARK}' içeren bir satır ekleyin "
        "(yalnızca ekleme ise: 'KIRICI değil — yalnızca ekleme: …'). Bkz. docs/stability.md.",
    ]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True)
    args = ap.parse_args()
    changed = _git("diff", "--name-only", f"{args.base}...HEAD").splitlines()
    diff = _git("diff", "-U0", f"{args.base}...HEAD", "--", CHANGELOG)
    changelog = _git("show", f"HEAD:{CHANGELOG}")
    found = problems(changed, added_lines(diff), unreleased_range(changelog))
    for line in found:
        print(line)
    if found:
        return 1
    snaps = snapshot_changes(changed)
    if snaps:
        print(f"Kırıcı değişiklik bekçisi: {len(snaps)} anlık görüntü değişti, CHANGELOG işaretli.")
    else:
        print("Kırıcı değişiklik bekçisi: anlık görüntü değişmedi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
