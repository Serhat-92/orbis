"""Golden dosyalarını yeniden üretir. Fark kod incelemesinde gözle kontrol edilmelidir.

Kullanım: python -m tests.golden.update_golden
"""

from __future__ import annotations

import json
from pathlib import Path

from aracim.parsers.base import ParseContext
from aracim.parsers.nmap_xml import NmapXmlParser

ROOT = Path(__file__).parent
FIXTURES = ROOT.parent / "fixtures" / "nmap"


def render(fixture: Path) -> dict[str, object]:
    r = NmapXmlParser().parse(fixture, ParseContext(scan_id="golden"))
    return {
        "status": r.status.value,
        "tool_version": r.tool_version,
        "warnings": r.warnings,
        "observations": [o.as_dict() for o in r.observations],
    }


def golden_path(fixture: Path) -> Path:
    rel = fixture.relative_to(FIXTURES)
    return ROOT / "nmap_xml@1" / rel.with_suffix(".json")


def main() -> None:
    for fx in sorted(FIXTURES.rglob("*.xml")):
        out = golden_path(fx)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(render(fx), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"yazıldı: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
