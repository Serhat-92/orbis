"""KB kapsam ölçütü (Faz 7 dal 4; ``docs/stability.md`` "desteklenen parametreler").

Çekirdek bir aracın **desteklenen** parametreleri:

- profillerde kullanılanlar ve orbis'in komuta kendisi eklediği bayraklar (önizlemede görünür);
- ham argümanda **yasak** bayraklar (her biri "neden yasak" açıklamasıyla);
- ham argüman olarak izin verilen yaygın seçenekler: KB'de girdisi olup yukarıdakilerden
  olmayanlar (seçilmiş liste; girdinin varlığı listeyi tanımlar).

Her girdi için Türkçe ve İngilizce metin, doğrulama işareti ve (yasaksa) neden gerekir.
``scripts/kb_coverage.py`` raporu yazar; ``tests/unit/test_kb_lint.py`` tamamlanan araçlar için
eksiksizliği zorlar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from orbis.adapters.base import ScanRequest
from orbis.knowledge.schema import TEXT_FIELDS, ParamDoc
from orbis.knowledge.service import KnowledgeService

CORE_TOOLS = ("nmap", "httpx", "dnsx", "ffuf", "gobuster", "whatweb")
_TARGETS = {
    "ip": "192.0.2.10",
    "url": "http://192.0.2.10/",
    "hostname": "app.example.com",
    "cidr": "192.0.2.0/30",
}
# Platform genelindeki yasak listesinde olup bu aracın seçeneği olmayanlar (belgelenmez)
_NOT_TOOL_FLAGS = {
    "nmap": {"-o", "--output", "-output", "--output-file", "--input-file", "-input-file", "-list"},
}


@dataclass
class ToolCoverage:
    tool: str
    profile: set[str] = field(default_factory=set)
    added: set[str] = field(default_factory=set)
    forbidden: set[str] = field(default_factory=set)
    documented: set[str] = field(default_factory=set)  # KB'deki tüm belirteçler (takma adlar dahil)
    missing: set[str] = field(default_factory=set)  # gerekli ama KB'de yok
    missing_en: set[str] = field(default_factory=set)
    missing_reason: set[str] = field(default_factory=set)  # yasak ama neden yazılmamış
    unverified: set[str] = field(default_factory=set)  # verified: false
    unmarked: set[str] = field(default_factory=set)  # doğrulama işareti yok
    raw_documented: set[str] = field(default_factory=set)  # izin verilen yaygın seçenekler
    tool_en: bool = False

    @property
    def required(self) -> set[str]:
        return self.profile | self.added | self.forbidden

    @property
    def complete(self) -> bool:
        return not (
            self.missing
            or self.missing_en
            or self.missing_reason
            or self.unverified
            or self.unmarked
            or not self.tool_en
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "required": len(self.required),
            "profile": len(self.profile),
            "added": len(self.added),
            "forbidden": len(self.forbidden),
            "raw_documented": len(self.raw_documented),
            "entries": len(self.documented),
            "missing": sorted(self.missing),
            "missing_en": sorted(self.missing_en),
            "missing_reason": sorted(self.missing_reason),
            "unverified": sorted(self.unverified),
            "unmarked": sorted(self.unmarked),
            "tool_en": self.tool_en,
            "complete": self.complete,
        }


def _flag(token: str) -> str:
    return token.split("=", 1)[0]


def adapter_tokens(adapter: Any) -> tuple[set[str], set[str], set[str]]:
    """(profillerdeki, orbis'in eklediği, ham argümanda yasak) bayraklar."""
    from orbis.adapters.nmap.adapter import FORBIDDEN_RAW_FLAGS as NMAP_FORBIDDEN  # noqa: PLC0415

    m = adapter.manifest
    profile: set[str] = set()
    seen: set[str] = set()
    for name, prof in m.profiles.items():
        profile |= {_flag(t) for t in prof.args if t.startswith("-")}
        opts: dict[str, object] = {}
        if m.requires_wordlist:
            opts["wordlist"] = "/nonexistent/words.txt"
        if adapter.id == "dnsx":
            opts["resolver"] = "192.0.2.53"
        req = ScanRequest((_TARGETS[m.target_kinds[0]],), name, options=opts)
        spec = adapter.build(req, Path("/nonexistent/workdir"))
        seen |= {_flag(t) for t in spec.argv[1:] if t.startswith("-") and t != "--"}
    added = seen - profile
    if adapter.id == "nmap":
        forbidden = set(NMAP_FORBIDDEN) - _NOT_TOOL_FLAGS["nmap"]
    else:
        forbidden = set(m.forbidden_raw_flags)
    return profile, added, forbidden


def _has_en(doc: ParamDoc) -> bool:
    if doc.en is None:
        return False
    return all(not getattr(doc, f) or getattr(doc.en, f) for f in TEXT_FIELDS)


def tool_coverage(tool: str, kb: KnowledgeService | None = None) -> ToolCoverage:
    from orbis.plugins.manager import BUILTIN  # noqa: PLC0415

    kb = kb or KnowledgeService()
    adapter = next(f() for f in BUILTIN if f().id == tool)
    profile, added, forbidden = adapter_tokens(adapter)
    docs = kb.param_docs(tool)
    by_token: dict[str, ParamDoc] = {}
    for doc in docs.values():
        by_token[doc.token] = doc
        for alias in doc.aliases:
            by_token.setdefault(alias, doc)
    cov = ToolCoverage(tool, profile, added, forbidden, set(by_token))
    cov.missing = cov.required - set(by_token)
    for doc in docs.values():
        if not _has_en(doc):
            cov.missing_en.add(doc.token)
        if doc.verified is False:
            cov.unverified.add(doc.token)
        elif doc.verified is None:
            cov.unmarked.add(doc.token)
    cov.missing_reason = {
        t for t in forbidden if t in by_token and not by_token[t].forbidden_reason
    }
    names = {doc.token for doc in docs.values()}
    cov.raw_documented = (
        names
        - cov.required
        - {doc.token for doc in docs.values() if set(doc.aliases) & cov.required}
    )
    tool_doc = kb.tool(tool, "en")
    tr_doc = kb.tool(tool, "tr")
    cov.tool_en = bool(tool_doc and tr_doc and tool_doc.summary != tr_doc.summary)
    return cov


def report(tools: tuple[str, ...] = CORE_TOOLS) -> list[ToolCoverage]:
    kb = KnowledgeService()
    return [tool_coverage(t, kb) for t in tools]
