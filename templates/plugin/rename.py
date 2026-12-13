"""Şablonu kendi aracınıza göre adlandırır: ``python rename.py <araç>``.

``mytool`` → ``<araç>`` (adaptör kimliği, çalıştırılabilir ad, parser kimliği),
``orbis_mytool`` → ``orbis_<araç>`` (Python paketi), ``orbis-mytool`` → ``orbis-<araç>``
(dağıtım), ``Mytool`` → ``<Araç>`` (sınıf adları). Dosya ve dizin adları da değişir.
Yalnızca standart kütüphane; bir kez çalıştırın, sonra bu dosyayı silebilirsiniz.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

OLD = "mytool"
TEXT_SUFFIXES = {".py", ".toml", ".yaml", ".yml", ".md", ".jsonl", ".json", ".txt", ""}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "dist", "build"}


def _files(root: Path) -> list[Path]:
    out = []
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file() and path.suffix in TEXT_SUFFIXES and path.name != "rename.py":
            out.append(path)
    return out


def rename(root: Path, new: str) -> list[Path]:
    """Metinleri ve yolları değiştirir; değişen dosyaları döndürür."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", new):
        raise ValueError("araç adı küçük harf, rakam ve '_' olmalı (ör. acmescan)")
    if new == OLD:
        raise ValueError("yeni ad şablondakiyle aynı")
    pairs = [
        (f"orbis_{OLD}", f"orbis_{new}"),
        (f"orbis-{OLD}", f"orbis-{new.replace('_', '-')}"),
        (OLD.capitalize(), "".join(p.capitalize() for p in new.split("_"))),
        (OLD.upper(), new.upper()),
        (OLD, new),
    ]
    changed = []
    for path in _files(root):
        text = path.read_text(encoding="utf-8")
        updated = text
        for old, repl in pairs:
            updated = updated.replace(old, repl)
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            changed.append(path)
    # Derindeki yollar önce (alt dizinler üst dizinden önce taşınır)
    for path in sorted(root.rglob(f"*{OLD}*"), key=lambda p: len(p.parts), reverse=True):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        name = path.name
        for old, repl in pairs:
            name = name.replace(old, repl)
        path.rename(path.with_name(name))
    return changed


def main() -> int:
    if len(sys.argv) != 2:
        print("kullanım: python rename.py <araç>", file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parent
    try:
        changed = rename(root, sys.argv[1])
    except ValueError as exc:
        print(f"hata: {exc}", file=sys.stderr)
        return 2
    print(f"{len(changed)} dosya güncellendi")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
