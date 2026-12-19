"""CLI başvurusu üreteci (Faz 7 dal 8): komut ağacından Markdown.

Metinler uygulamanın kendisinden gelir (``--help`` ile aynı Click nesneleri); el yazısı kopya
yoktur. Yardım metinleri modül yüklenirken çevrildiği için her dil ayrı süreçte üretilir:
``ORBIS_LANG`` orbis içe aktarılmadan önce ayarlanır.

    python scripts/cli_reference.py --lang en            # docs/en/cli-reference.md yazar
    python scripts/cli_reference.py --lang tr --check    # dosya güncel değilse çıkış 1

Belge elle düzenlenmez; komut ya da yardım metni değişince betik yeniden çalıştırılır
(``tests/unit/test_cli_reference.py`` kaymayı yakalar).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
OUTPUT = {"en": REPO / "docs" / "en" / "cli-reference.md", "tr": REPO / "docs" / "cli-reference.md"}
TEXT = {
    "en": {
        "title": "CLI reference",
        "note": "Generated from the command tree by `scripts/cli_reference.py`; do not edit by hand.",
        "lang": "Other language: [Türkçe](../cli-reference.md).",
        "options": "Options",
        "commands": "Commands",
        "arguments": "Arguments",
    },
    "tr": {
        "title": "CLI başvurusu",
        "note": "`scripts/cli_reference.py` komut ağacından üretir; elle düzenlenmez.",
        "lang": "Diğer dil: [English](en/cli-reference.md).",
        "options": "Seçenekler",
        "commands": "Komutlar",
        "arguments": "Argümanlar",
    },
}
# Kabuk tamamlama seçenekleri Typer'ındır, orbis'in değil; başvuruda gürültü.
SKIP_OPTIONS = {"install_completion", "show_completion"}


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def render(lang: str) -> str:
    os.environ["ORBIS_LANG"] = lang
    import typer.main  # noqa: PLC0415 — ORBIS_LANG'dan sonra

    from orbis.cli.main import app  # noqa: PLC0415

    t = TEXT[lang]
    root = typer.main.get_command(app)
    out = [f"# {t['title']}", "", f"> {t['note']}", ">", f"> {t['lang']}", ""]

    # Typer 0.29 click'i kendi içinde (özel modül) taşır; sınıflar yerine niteliklere bakılır.
    def walk(cmd: Any, path: list[str], ctx: Any) -> None:
        name = " ".join(path)
        level = min(len(path) + 1, 4)
        out.append(f"{'#' * level} `{name}`")
        out.append("")
        if cmd.help:
            out.extend([_help(cmd.help), ""])
        out.extend(["```text", " ".join([name, *cmd.collect_usage_pieces(ctx)]), "```", ""])
        for kind, title in (("argument", t["arguments"]), ("option", t["options"])):
            params = [
                p
                for p in cmd.params
                if p.param_type_name == kind
                and not getattr(p, "hidden", False)
                and p.name not in SKIP_OPTIONS
            ]
            rows = [r for r in (p.get_help_record(ctx) for p in params) if r]
            if rows:
                out.extend([f"| {title} | |", "|---|---|"])
                out.extend([f"| `{_cell(name)}` | {_cell(desc)} |" for name, desc in rows])
                out.append("")
        if hasattr(cmd, "commands"):
            subs = [(n, c) for n, c in cmd.commands.items() if not c.hidden]
            if subs:
                out.extend([f"| {t['commands']} | |", "|---|---|"])
                out.extend(
                    [f"| `{n}` | {_cell(c.get_short_help_str(limit=200))} |" for n, c in subs]
                )
                out.append("")
            for n, c in subs:
                walk(c, [*path, n], type(ctx)(c, info_name=n, parent=ctx))

    walk(root, ["orbis"], root.make_context("orbis", [], resilient_parsing=True))
    return "\n".join(out).rstrip() + "\n"


def _help(text: str) -> str:
    # Click'in \b (paragrafı sarma) işaretini ve fazla boşluğu temizle; paragraflar korunur.
    paras = [" ".join(p.replace("\b", "").split()) for p in text.split("\n\n")]
    return "\n\n".join(p for p in paras if p)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", choices=sorted(OUTPUT), required=True)
    ap.add_argument("--check", action="store_true", help="yazma; dosya güncel değilse çıkış 1")
    args = ap.parse_args()
    text = render(args.lang)
    path = OUTPUT[args.lang]
    if args.check:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            print(
                f"{path.relative_to(REPO)} güncel değil: python scripts/cli_reference.py --lang {args.lang}"
            )
            return 1
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"yazıldı: {path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
