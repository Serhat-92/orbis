"""CHANGELOG parçaları: her PR ``changelog.d/`` altına bir dosya ekler, sürüm PR'ı birleştirir.

Neden: ``CHANGELOG.md``'nin ``[Unreleased]`` bölümünü her PR değiştirince her birleştirmeden
sonra açık PR'lar çakışıyordu. Artık PR'lar ``CHANGELOG.md``'ye dokunmaz; yalnızca sürüm PR'ı
(``release/*`` dalı) parçaları birleştirip siler.

Dosya adı: ``changelog.d/<PR-no ya da kısa-ad>.<tür>.md``; ad ``[a-z0-9-]+``. Türler ve
CHANGELOG başlıkları (mevcut biçimle aynı):

    breaking → KIRICI    security → Security    added → Added
    changed  → Changed   fixed    → Fixed       docs  → Docs

İçerik: isteğe bağlı ilk satır ``# konu`` (başlıkta parantez içinde görünür), ardından madde
işaretli metin. ``breaking`` parçası metninde ``KIRICI`` geçmelidir (bekçi bunu arar).

    python scripts/changelog.py check                      # parçaları doğrula
    python scripts/changelog.py pending                    # birleştirilmemiş parçalar
    python scripts/changelog.py build --version 1.0.0rc3 --date 2026-12-23

Neden towncrier değil: towncrier bir bağımlılık daha (CI'da kurulum, sürüm sabitleme) ve
Jinja şablonu ister; başlıkları türe göre gruplar ama mevcut biçimimizdeki parça başına konu
başlığını (``### Security (kapsam)``) ve ``breaking`` parçasında ``KIRICI`` zorunluluğunu
şablon/eklentiyle yazmayı gerektirir. Bu betik ~150 satır, yalnızca standart kütüphane.

``build``: ``[Unreleased]`` altındaki mevcut girdiler ve tüm parçalar ``## [sürüm] - tarih``
bölümüne taşınır (önce mevcut girdiler, sonra parçalar tür sırasıyla), ``[Unreleased]`` boş
kalır, parça dosyaları silinir. Yalnızca standart kütüphane.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FRAGMENTS = "changelog.d"
CHANGELOG = "CHANGELOG.md"
TYPES = {
    "breaking": "KIRICI",
    "security": "Security",
    "added": "Added",
    "changed": "Changed",
    "fixed": "Fixed",
    "docs": "Docs",
}
NAME = re.compile(r"^(?P<name>[a-z0-9][a-z0-9-]*)\.(?P<type>[a-z]+)\.md$")
MARK = "KIRICI"
IGNORED = {"README.md", ".gitkeep"}


@dataclass(frozen=True)
class Fragment:
    path: Path
    name: str
    type: str
    topic: str | None
    body: str

    def render(self) -> str:
        title = TYPES[self.type] + (f" ({self.topic})" if self.topic else "")
        return f"### {title}\n{self.body.rstrip()}\n"


def fragment_files(repo: Path = REPO) -> list[Path]:
    d = repo / FRAGMENTS
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.name not in IGNORED)


def parse(path: Path) -> tuple[Fragment | None, list[str]]:
    return parse_text(path, path.read_text(encoding="utf-8"))


def parse_text(path: Path, text: str) -> tuple[Fragment | None, list[str]]:
    """Parça adını ve metnini doğrular: (parça ya da None, hatalar)."""
    m = NAME.match(path.name)
    if m is None:
        return None, [f"{path.name}: ad <ad>.<tür>.md biçiminde olmalı (ad: a-z, 0-9, -)"]
    if m["type"] not in TYPES:
        return None, [f"{path.name}: bilinmeyen tür {m['type']!r}; geçerli: {', '.join(TYPES)}"]
    lines = text.strip("\n").splitlines()
    topic = None
    if lines and lines[0].startswith("# "):
        topic = lines[0][2:].strip() or None
        lines = lines[1:]
    body = "\n".join(lines).strip("\n")
    errors = []
    if not body.strip():
        errors.append(f"{path.name}: metin boş")
    if m["type"] == "breaking" and MARK not in body:
        errors.append(f"{path.name}: breaking parçasında '{MARK}' geçmeli")
    return Fragment(path, m["name"], m["type"], topic, body), errors


def load(repo: Path = REPO) -> tuple[list[Fragment], list[str]]:
    out: list[Fragment] = []
    errors: list[str] = []
    for path in fragment_files(repo):
        frag, errs = parse(path)
        errors += errs
        if frag is not None:
            out.append(frag)
    order = list(TYPES)
    out.sort(key=lambda f: (order.index(f.type), f.name))
    return out, errors


def build(changelog: str, fragments: list[Fragment], version: str, date: str) -> str:
    """``[Unreleased]`` içeriği + parçalar → ``## [sürüm] - tarih``; ``[Unreleased]`` boş kalır."""
    lines = changelog.splitlines(keepends=True)
    start = next((i for i, ln in enumerate(lines) if ln.startswith("## [Unreleased]")), None)
    if start is None:
        raise ValueError("CHANGELOG.md'de '## [Unreleased]' yok")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")), len(lines))
    existing = "".join(lines[start + 1 : end]).strip("\n")
    parts = [p for p in (existing, *(f.render().rstrip("\n") for f in fragments)) if p]
    if not parts:
        raise ValueError("birleştirilecek girdi yok: [Unreleased] boş ve parça yok")
    section = f"## [{version}] - {date}\n\n" + "\n\n".join(parts) + "\n\n"
    return "".join(lines[: start + 1]) + "\n" + section + "".join(lines[end:])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("pending")
    b = sub.add_parser("build")
    b.add_argument("--version", required=True)
    b.add_argument("--date", required=True, help="YYYY-AA-GG")
    args = ap.parse_args()
    fragments, errors = load()
    if errors:
        for e in errors:
            print(f"✖ {e}", file=sys.stderr)
        return 1
    if args.cmd == "check":
        print(f"✔ {len(fragments)} parça geçerli")
        return 0
    if args.cmd == "pending":
        for f in fragments:
            print(f.path.relative_to(REPO))
        return 0
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        print("✖ --date YYYY-AA-GG olmalı", file=sys.stderr)
        return 2
    path = REPO / CHANGELOG
    path.write_text(build(path.read_text(encoding="utf-8"), fragments, args.version, args.date))
    for f in fragments:
        f.path.unlink()
    print(f"✔ [{args.version}] yazıldı; {len(fragments)} parça birleştirildi ve silindi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
