"""Yayın öncesi denetim (Faz 7 dal 7): etiket ile sürüm aynı mı?

``release.yml``'in ``verify`` işi bunu yayından önce çalıştırır; başarısız olursa hiçbir şey
derlenmez ve yayımlanmaz. Denetlenenler:

- etiket ``vX.Y.Z`` ya da ön sürüm ``vX.Y.Z{a,b,rc}N`` biçiminde;
- etiketin sürümü ``pyproject.toml``'daki ``project.version`` ile aynı;
- ``src/orbis/__init__.py``'deki ``__version__`` ile aynı;
- ``CHANGELOG.md``'de ``## [X.Y.Z…] - YYYY-MM-DD`` başlığı var;
- ``changelog.d/``'de birleştirilmemiş parça kalmamış (``scripts/changelog.py build``).

Çıktı (``$GITHUB_OUTPUT`` için): ``version=…`` ve ``prerelease=true|false``.

    python scripts/release_check.py v1.0.0rc1
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TAG = re.compile(r"^v(?P<version>\d+\.\d+\.\d+(?P<pre>(?:a|b|rc)\d+)?)$")
INIT_VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.M)


def pending_fragments(repo: Path = REPO) -> list[str]:
    """``changelog.d/``'de kalan parçalar: sürüm PR'ı hepsini CHANGELOG.md'ye birleştirmeli."""
    d = repo / "changelog.d"
    left = (
        sorted(
            p.name for p in d.glob("*") if p.is_file() and p.name not in {"README.md", ".gitkeep"}
        )
        if d.is_dir()
        else []
    )
    if not left:
        return []
    return [
        f"changelog.d/'de birleştirilmemiş {len(left)} parça var ({', '.join(left)}): "
        "sürüm PR'ında python scripts/changelog.py build çalıştırın"
    ]


def check(tag: str, repo: Path = REPO) -> tuple[str, bool, list[str]]:
    """(sürüm, ön sürüm mü, hatalar). Hata listesi boşsa yayına uygundur."""
    m = TAG.fullmatch(tag)
    if m is None:
        return (
            "",
            False,
            [f"etiket biçimi geçersiz: {tag!r} (beklenen vX.Y.Z veya vX.Y.Z{{a,b,rc}}N)"],
        )
    version, prerelease = m["version"], m["pre"] is not None
    errors: list[str] = []
    project = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != version:
        errors.append(f"pyproject.toml sürümü {project['version']!r}, etiket {version!r}")
    init = INIT_VERSION.search((repo / "src" / "orbis" / "__init__.py").read_text(encoding="utf-8"))
    if init is None or init[1] != version:
        found = init[1] if init else None
        errors.append(f"orbis.__version__ {found!r}, etiket {version!r}")
    changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = re.compile(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", re.M)
    if not heading.search(changelog):
        errors.append(f"CHANGELOG.md'de '## [{version}] - YYYY-MM-DD' başlığı yok")
    errors += pending_fragments(repo)
    return version, prerelease, errors


def main() -> int:
    if len(sys.argv) != 2:
        print("kullanım: release_check.py <etiket>", file=sys.stderr)
        return 2
    version, prerelease, errors = check(sys.argv[1])
    for e in errors:
        print(f"✖ {e}", file=sys.stderr)
    if errors:
        return 1
    print(f"version={version}")
    print(f"prerelease={'true' if prerelease else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
