"""CHANGELOG bekçisi: kırıcı değişiklik işaretli mi, CHANGELOG parçaları kurallara uyuyor mu?

    python scripts/check_breaking.py --base origin/main [--head-ref <dal>]

CI'daki zorunlu ``test`` işinin "CHANGELOG bekçisi" adımı çalıştırır; dal adı varsayılan
olarak ``GITHUB_HEAD_REF``'ten gelir. Kurallar (``scripts/changelog.py``, ``changelog.d/README.md``, docs/stability.md):

1. ``tests/compat/snapshots/`` altında bir dosya değişirse PR, metninde ``KIRICI`` geçen bir
   ``changelog.d/`` parçası ekler ya da değiştirir. Yalnızca ekleme ise de bunu yazar, ör.
   "KIRICI değil — yalnızca ekleme: …". Hangi değişikliğin kırıcı olduğunu ``tests/compat``
   söyler; bu betik kaydın düşülmesini zorlar.
2. PR'lar ``CHANGELOG.md``'yi değiştirmez; yalnızca sürüm PR'ı (``release/*`` dalı) parçaları
   birleştirir (``python scripts/changelog.py build``).
3. Her PR en az bir parça ekler ya da değiştirir. Dependabot PR'ları (``dependabot/*``) ve
   sürüm PR'ı muaftır; sürüm PR'ı ise ``changelog.d/``'de parça bırakmaz.
4. PR'ın eklediği ya da değiştirdiği parçalar geçerlidir (ad, tür, ``breaking``'de ``KIRICI``).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import changelog  # aynı dizindeki betik (yalnızca standart kütüphane)

SNAPSHOTS = "tests/compat/snapshots/"
CHANGELOG = "CHANGELOG.md"
MARK = "KIRICI"
EXEMPT_FRAGMENT = ("dependabot/", "release/")


def snapshot_changes(paths: Iterable[str]) -> list[str]:
    return sorted(p for p in paths if p.startswith(SNAPSHOTS))


def fragment_paths(paths: Iterable[str]) -> list[str]:
    return sorted(
        p
        for p in paths
        if p.startswith(changelog.FRAGMENTS + "/")
        and p.count("/") == 1
        and Path(p).name not in changelog.IGNORED
    )


def problems(
    changed: list[str], fragments: dict[str, str], head_ref: str, remaining: int = 0
) -> list[str]:
    """``changed``: PR'da eklenen/değişen/silinen yollar; ``fragments``: PR'ın eklediği ya da
    değiştirdiği (HEAD'de var olan) parçaların yolu → metni; ``head_ref``: PR dalı;
    ``remaining``: HEAD'de ``changelog.d/``'de kalan parça sayısı."""
    out: list[str] = []
    release = head_ref.startswith("release/")
    if CHANGELOG in changed and not release:
        out.append(
            "PR'lar CHANGELOG.md'yi değiştirmez: değişikliği changelog.d/<PR-no ya da kısa-ad>."
            "<tür>.md dosyasına yazın (türler: " + ", ".join(changelog.TYPES) + "). "
            "Parçaları yalnızca sürüm PR'ı (release/* dalı) birleştirir. Bkz. changelog.d/README.md."
        )
    if release and remaining:
        out.append(
            f"Sürüm PR'ı changelog.d/'de {remaining} parça bırakıyor: "
            "python scripts/changelog.py build --version X.Y.Z --date YYYY-AA-GG çalıştırın."
        )
    for path, text in fragments.items():
        _frag, errs = changelog.parse_text(Path(path), text)
        out += [f"changelog.d: {e}" for e in errs]
    snaps = snapshot_changes(changed)
    if snaps and not any(MARK in text for text in fragments.values()):
        out += [
            "Uyumluluk anlık görüntüsü değişti: " + ", ".join(snaps),
            f"Bu PR'da metninde '{MARK}' geçen bir changelog.d/ parçası ekleyin "
            "(kırıcıysa <ad>.breaking.md; yalnızca ekleme ise ör. <ad>.changed.md içinde "
            "'KIRICI değil — yalnızca ekleme: …'). Bkz. docs/stability.md.",
        ]
    if not fragments and not head_ref.startswith(EXEMPT_FRAGMENT):
        out.append(
            "Bu PR changelog.d/ parçası eklemiyor: değişikliği "
            "changelog.d/<PR-no ya da kısa-ad>.<tür>.md dosyasına yazın (türler: "
            + ", ".join(changelog.TYPES)
            + "). Bkz. changelog.d/README.md."
        )
    return out


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--head-ref", default=os.environ.get("GITHUB_HEAD_REF", ""))
    args = ap.parse_args()
    changed = _git("diff", "--name-only", f"{args.base}...HEAD").splitlines()
    present = _git("diff", "--name-only", "--diff-filter=d", f"{args.base}...HEAD").splitlines()
    fragments = {p: _git("show", f"HEAD:{p}") for p in fragment_paths(present)}
    remaining = len(fragment_paths(_git("ls-tree", "--name-only", "-r", "HEAD").splitlines()))
    found = problems(changed, fragments, args.head_ref, remaining)
    for line in found:
        print(line)
    if found:
        return 1
    snaps = snapshot_changes(changed)
    if snaps:
        print(f"CHANGELOG bekçisi: {len(snaps)} anlık görüntü değişti, KIRICI parçası var.")
    else:
        print(f"CHANGELOG bekçisi: kurallar sağlanıyor ({len(fragments)} parça).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
