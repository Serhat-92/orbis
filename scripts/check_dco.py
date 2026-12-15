"""DCO denetimi: bir PR'daki her commit'te ``Signed-off-by:`` satırı var mı?

    python scripts/check_dco.py --base origin/main

Birleştirme commit'leri ve bot hesaplarının commit'leri (yazar adı ``[bot]`` ile biten, ör.
Dependabot) muaftır. CONTRIBUTING.md: commit'ler ``git commit -s`` ile imzalanır.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from dataclasses import dataclass

SIGNOFF = re.compile(r"^Signed-off-by: .+ <[^<>@\s]+@[^<>\s]+>\s*$", re.MULTILINE)
SEP, END = "\x00", "\x1e"


@dataclass(frozen=True)
class Commit:
    sha: str
    author: str
    parents: int
    message: str


def missing(commits: list[Commit]) -> list[Commit]:
    """İmzası eksik commit'ler (birleştirme ve bot commit'leri hariç)."""
    return [
        c
        for c in commits
        if c.parents < 2 and not c.author.endswith("[bot]") and not SIGNOFF.search(c.message)
    ]


def commits(base: str) -> list[Commit]:
    out = subprocess.run(
        # Ayırıcılar git'in kaçışlarıyla (%x00, %x1e): argv'de NUL baytı olamaz
        ["git", "log", "--format=%H%x00%an%x00%P%x00%B%x1e", f"{base}..HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    result = []
    for record in filter(None, (r.strip("\n") for r in out.split(END))):
        sha, author, parents, message = record.split(SEP, 3)
        result.append(Commit(sha, author, len(parents.split()), message))
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True)
    args = ap.parse_args()
    found = commits(args.base)
    bad = missing(found)
    for c in bad:
        print(f"İmzasız commit: {c.sha[:12]} {c.message.splitlines()[0] if c.message else ''}")
    if bad:
        print("Commit'leri `git commit -s` ile imzalayın (bkz. CONTRIBUTING.md).")
        return 1
    print(f"DCO: {len(found)} commit denetlendi, hepsi imzalı (bot/birleştirme muaf).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
