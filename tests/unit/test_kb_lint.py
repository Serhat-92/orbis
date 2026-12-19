"""KB lint (Faz 7 dal 4): şema, bağlantılar ve kapsam ölçütü.

- Çekirdek KB dosyaları sıkı şemaya uyar (bilinmeyen anahtar hata), belirteç ve takma adlar
  araç içinde tekildir, ``see_also`` var olan bir girdiye, ``docs`` aracın resmi alan adına
  (https) işaret eder. Ağ yok: bağlantılar açılmaz, yalnızca biçim ve alan adı denetlenir.
- Plugin ve şablon KB'leri gevşek şemaya uyar (eski dosyalar geçerli kalır).
- Önizleme: çekirdek araçların hiçbir profilinde "açıklama yok" çıkmaz (tr ve en).
- ``COMPLETE`` içindeki araçlar eksiksizdir: gerekli her bayrak için girdi, her girdide İngilizce,
  yasak bayraklarda neden, doğrulama işareti; önizlemedeki İngilizce açıklamalar Türkçeye düşmez.
  Dal 4 sonunda tüm çekirdek araçlar buradadır; yeni çekirdek araç eklenince KB'si de gelmelidir.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

from orbis.adapters.base import ScanRequest
from orbis.adapters.common import NO_EXPLANATION
from orbis.knowledge.coverage import CORE_TOOLS, adapter_tokens, tool_coverage
from orbis.knowledge.schema import ParamDoc, StrictParamDoc, StrictToolDoc, ToolDoc
from orbis.knowledge.service import DATA_DIR, KnowledgeService
from orbis.plugins.manager import BUILTIN

ROOT = Path(__file__).parents[2]
COMPLETE: set[str] = {"nmap", "httpx", "dnsx", "ffuf", "gobuster", "whatweb"}
DOC_HOSTS = {
    "nmap": {"nmap.org"},
    "httpx": {"docs.projectdiscovery.io", "github.com"},
    "dnsx": {"docs.projectdiscovery.io", "github.com"},
    "ffuf": {"github.com"},
    "gobuster": {"github.com"},
    "whatweb": {"github.com", "morningstarsecurity.com"},
}
VERSION = re.compile(r"\d+(\.\d+){0,2}")


def files(tool: str) -> list[Path]:
    return sorted((DATA_DIR / "tools" / tool / "params").glob("*.yaml"))


@pytest.mark.parametrize("tool", CORE_TOOLS)
def test_core_kb_files_follow_the_strict_schema(tool: str) -> None:
    StrictToolDoc.model_validate(
        yaml.safe_load((DATA_DIR / "tools" / tool / "tool.yaml").read_text(encoding="utf-8"))
    )
    seen: dict[str, str] = {}
    for f in files(tool):
        doc = StrictParamDoc.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))
        for name in (doc.token, *doc.aliases):
            assert name not in seen, f"{tool}: {name} hem {seen[name]} hem {f.name}"
            seen[name] = f.name
        for v in (doc.since, doc.until):
            assert v is None or VERSION.fullmatch(v), (f.name, v)


@pytest.mark.parametrize("tool", CORE_TOOLS)
def test_links_resolve(tool: str) -> None:
    kb = KnowledgeService()
    docs = kb.param_docs(tool)
    names = set(docs) | {a for d in docs.values() for a in d.aliases}
    tool_doc = kb.tool(tool)
    assert tool_doc is not None
    for d in [*docs.values()]:
        for ref in d.see_also:
            assert ref in names, f"{tool} {d.token}: see_also {ref} yok"
        if d.docs:
            host = urlsplit(d.docs).hostname or ""
            assert host in DOC_HOSTS[tool], f"{tool} {d.token}: {d.docs}"
    if tool_doc.docs:
        assert (urlsplit(tool_doc.docs).hostname or "") in DOC_HOSTS[tool]


def test_plugin_and_template_kb_still_load() -> None:
    paths = [
        *ROOT.glob("plugins/*/src/*/knowledge"),
        *ROOT.glob("templates/plugin/src/*/knowledge"),
    ]
    assert paths
    for kb_dir in paths:
        ToolDoc.model_validate(yaml.safe_load((kb_dir / "tool.yaml").read_text(encoding="utf-8")))
        for f in sorted((kb_dir / "params").glob("*.yaml")):
            ParamDoc.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))


def _explain_all(lang: str) -> list[tuple[str, str, str, str, bool]]:
    """(araç, profil, belirteç, açıklama, İngilizce mi) — her profilin önizlemesi."""
    from orbis.i18n import set_language

    out = []
    set_language(lang)
    try:
        for factory in BUILTIN:
            a = factory()
            for profile in a.manifest.profiles:
                opts: dict[str, object] = {}
                if a.manifest.requires_wordlist:
                    opts["wordlist"] = "/nonexistent/words.txt"
                if a.id == "dnsx":
                    opts["resolver"] = "192.0.2.53"
                kind = a.manifest.target_kinds[0]
                target = {"ip": "192.0.2.10", "url": "http://192.0.2.10/"}.get(
                    kind, "app.example.com"
                )
                spec = a.build(ScanRequest((target,), profile, options=opts), Path("/x"))
                for e in a.explain(spec):
                    entry = a.kb.param(a.id, e.token.split()[0].split("=")[0], lang)
                    out.append(
                        (a.id, profile, e.token, e.summary, bool(entry and entry.lang == "en"))
                    )
    finally:
        set_language(None)
    return out


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_preview_has_no_missing_explanations(lang: str) -> None:
    rows = _explain_all(lang)
    assert rows
    missing = [(t, p, tok) for t, p, tok, summary, _en in rows if summary == NO_EXPLANATION]
    assert missing == []


def test_every_core_tool_is_complete() -> None:
    """Dal 4 kabulü: tüm çekirdek araçlar tam; bir araç listeden düşerse ya da yeni çekirdek araç
    KB'siz eklenirse test kırılır."""
    assert set(CORE_TOOLS) == COMPLETE


def test_complete_tools_preview_in_english() -> None:
    rows = _explain_all("en")
    fallback = [
        (t, p, tok)
        for t, p, tok, _s, is_en in rows
        if t in COMPLETE and tok.startswith("-") and tok != "--" and not is_en
    ]
    assert fallback == []


@pytest.mark.parametrize("tool", sorted(COMPLETE) or ["(henüz yok)"])
def test_complete_tools_are_fully_covered(tool: str) -> None:
    if tool not in CORE_TOOLS:
        pytest.skip("henüz tamamlanan araç yok")
    cov = tool_coverage(tool)
    assert cov.complete, cov.as_dict()


def test_coverage_tokens_come_from_the_adapters() -> None:
    nmap = next(f() for f in BUILTIN if f().id == "nmap")
    profile, added, forbidden = adapter_tokens(nmap)
    assert {"-sV", "--top-ports"} <= profile and "-oX" in added
    assert "-iL" in forbidden and "-o" not in forbidden  # platform geneli, nmap seçeneği değil


def _kb(tmp_path: Path) -> KnowledgeService:
    tool = tmp_path / "tools" / "demo"
    (tool / "params").mkdir(parents=True)
    (tool / "tool.yaml").write_text(
        "name: Demo\nsummary: Örnek araç.\ndocs: https://example.org/\n"
        "en:\n  summary: Sample tool.\n",
        encoding="utf-8",
    )
    (tool / "params" / "sc.yaml").write_text(
        "token: -status-code\naliases: [-sc]\nsummary: Durum kodunu gösterir.\n"
        "when_to_use: Her zaman.\nperformance: Ek istek yok.\nforbidden_reason: ''\n"
        "verified: {source: help, version: '1.13.0'}\n"
        "en:\n  summary: Shows the status code.\n  when_to_use: Always.\n",
        encoding="utf-8",
    )
    (tool / "params" / "x.yaml").write_text(
        "token: -x\nsummary: Yalnızca Türkçe.\nverified: false\nbogus: 1\n", encoding="utf-8"
    )
    return KnowledgeService(tmp_path)


def test_english_layer_falls_back_field_by_field(tmp_path: Path) -> None:
    kb = _kb(tmp_path)
    en = kb.param("demo", "-status-code", "en")
    assert en is not None
    assert (en.summary, en.when_to_use, en.lang) == ("Shows the status code.", "Always.", "en")
    assert en.performance == "Ek istek yok."  # İngilizcesi yok: Türkçe
    assert en.verified == "help 1.13.0"
    tr = kb.param("demo", "-status-code", "tr")
    assert tr is not None and tr.summary == "Durum kodunu gösterir." and tr.lang == "tr"
    only_tr = kb.param("demo", "-x", "en")
    assert only_tr is not None and only_tr.lang == "tr" and only_tr.verified == "not verified"
    tool = kb.tool("demo", "en")
    assert tool is not None and tool.summary == "Sample tool." and tool.docs


def test_aliases_find_the_same_entry(tmp_path: Path) -> None:
    kb = _kb(tmp_path)
    by_alias = kb.param("demo", "-sc", "en")
    assert by_alias is not None and by_alias.token == "-status-code"
    assert kb.param("demo", "-nope") is None


def test_unknown_keys_are_ignored_at_runtime_but_rejected_by_lint(tmp_path: Path) -> None:
    kb = _kb(tmp_path)
    assert kb.param("demo", "-x") is not None
    raw = yaml.safe_load((tmp_path / "tools/demo/params/x.yaml").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="bogus"):
        StrictParamDoc.model_validate(raw)
