"""Golden dosyalarını yeniden üretir. Fark kod incelemesinde gözle kontrol edilmelidir.

Kullanım: python -m tests.golden.update_golden
"""

from __future__ import annotations

import json
from pathlib import Path

from orbis.parsers.base import ParseContext, get_parser

ROOT = Path(__file__).parent
FIXTURES = ROOT.parent / "fixtures"

# anahtar → (parser, dosya uzantıları, target_hint). Anahtar fixture dizinidir; bir dizini birden
# çok parser sürümü okuyorsa ek anahtarlar FIXTURE_DIR ile o dizine bağlanır.
PARSERS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "nmap": ("nmap_xml@1", (".xml",), ()),
    "ffuf": ("ffuf_json@1", (".json",), ()),
    "whatweb": ("whatweb_json@1", (".json",), ()),
    "httpx": ("httpx_jsonl@1", (".jsonl",), ()),
    "gobuster": ("gobuster_text@1", (".txt",), ("http://192.0.2.10:18080/",)),
    "dnsx": ("dnsx_jsonl@1", (".jsonl",), ()),
    # @2 (korelasyon Seviye 3) aynı httpx fixture'larını okur; @1 golden'ları değişmez
    "httpx@2": ("httpx_jsonl@2", (".jsonl",), ()),
}
FIXTURE_DIR = {"httpx@2": "httpx"}


def fixtures() -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for tool, (_ref, exts, _hint) in PARSERS.items():
        for p in sorted((FIXTURES / FIXTURE_DIR.get(tool, tool)).rglob("*")):
            if p.suffix in exts and p.is_file():
                out.append((tool, p))
    return out


def render(fixture: Path, tool: str = "nmap") -> dict[str, object]:
    ref, _exts, hint = PARSERS[tool]
    r = get_parser(ref).parse(fixture, ParseContext(scan_id="golden", target_hint=hint))
    return {
        "status": r.status.value,
        "tool_version": r.tool_version,
        "warnings": r.warnings,
        "observations": [o.as_dict() for o in r.observations],
    }


def golden_path(fixture: Path, tool: str = "nmap") -> Path:
    rel = fixture.relative_to(FIXTURES / FIXTURE_DIR.get(tool, tool))
    return ROOT / PARSERS[tool][0] / rel.with_suffix(".json")


def main() -> None:
    for tool, fx in fixtures():
        out = golden_path(fx, tool)
        out.parent.mkdir(parents=True, exist_ok=True)
        data = render(fx, tool)
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"yazıldı: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
