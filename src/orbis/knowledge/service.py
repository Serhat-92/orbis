"""Yerleşik bilgi sistemi: parametre ve hata açıklamaları (spec 5.7)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib import resources
from pathlib import Path

import yaml

from orbis.knowledge.schema import ParamDoc, ToolDoc

DATA_DIR = Path(str(resources.files("orbis.knowledge") / "data"))


@dataclass(frozen=True)
class ParamEntry:
    """Bir parametrenin açıklaması, istenen dilde (alan alan Türkçeye düşer)."""

    tool: str
    token: str
    summary: str
    details: str = ""
    takes_value: bool = False
    risk: str | None = None
    requires_root: bool = False
    when_to_use: str = ""
    performance: str = ""
    see_also: tuple[str, ...] = ()
    docs: str = ""
    aliases: tuple[str, ...] = ()
    forbidden_reason: str = ""
    since: str | None = None
    until: str | None = None
    verified: str | None = None  # "help 7.993" | "doğrulanmadı" | None (işaretlenmemiş)
    lang: str = "tr"  # metinlerin geldiği dil (İngilizcesi yoksa "tr")


@dataclass(frozen=True)
class ErrorEntry:
    code: str
    title: str
    details: str = ""
    fix: str = ""


@dataclass(frozen=True)
class ToolEntry:
    id: str
    name: str
    summary: str
    details: str = ""
    docs: str = ""


class KnowledgeService:
    """Çekirdek KB + plugin'lerin kendi KB dizinleri (Faz 6: plugin, açıklamalarını kendisi
    taşır; ``tool.yaml`` ve ``params/*.yaml``, çekirdekle aynı biçim)."""

    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = data_dir
        self._tool_dirs: dict[str, Path] = {}

    def add_tool_source(self, tool: str, directory: Path) -> None:
        """Bir plugin aracının KB dizini (``tool.yaml`` + ``params/``)."""
        self._tool_dirs[tool] = directory

    def tool_dir(self, tool: str) -> Path:
        return self._tool_dirs.get(tool, self.data_dir / "tools" / tool)

    def param(self, tool: str, token: str, lang: str | None = None) -> ParamEntry | None:
        """Parametre açıklaması (``token`` ya da bir ``aliases`` yazımı), etkin arayüz dilinde."""
        docs = _load_params(self.tool_dir(tool))
        doc = docs.get(token) or _aliases(self.tool_dir(tool)).get(token)
        return _entry(tool, doc, _lang(lang)) if doc is not None else None

    def params(self, tool: str, lang: str | None = None) -> dict[str, ParamEntry]:
        code = _lang(lang)
        return {
            tok: _entry(tool, doc, code) for tok, doc in _load_params(self.tool_dir(tool)).items()
        }

    def param_docs(self, tool: str) -> dict[str, ParamDoc]:
        """Ham dosya kayıtları (her iki dil; lint ve kapsam raporu için)."""
        return dict(_load_params(self.tool_dir(tool)))

    def allowed_spellings(self, tool: str) -> frozenset[str]:
        """KB'de yasak olmayan (``forbidden_reason`` taşımayan) tüm bayrak yazımları.

        getopt tarzı araçlarda ham argüman denetimi, yasak bir uzun seçeneğin öneki olan ama
        aracın kendi, izinli seçeneği olan adları (nmap ``--exclude``, whatweb ``--cookie``)
        bununla ayırır. KB'si olmayan araç için boş küme: denetim daha katı olur."""
        try:
            docs = self.param_docs(tool)
        except (OSError, ValueError):
            return frozenset()
        return frozenset(
            spelling
            for doc in docs.values()
            if not doc.forbidden_reason
            for spelling in (doc.token, *doc.aliases)
            if spelling.startswith("-")
        )

    def tool(self, tool: str, lang: str | None = None) -> ToolEntry | None:
        path = self.tool_dir(tool) / "tool.yaml"
        if not path.is_file():
            return None
        doc = ToolDoc.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        en = doc.en if _lang(lang) == "en" else None
        return ToolEntry(
            id=tool,
            name=doc.name,
            summary=(en.summary if en and en.summary else doc.summary),
            details=(en.details if en and en.details else doc.details),
            docs=doc.docs,
        )

    def error(self, code: str, lang: str | None = None) -> ErrorEntry | None:
        """Hata kodu açıklaması etkin arayüz dilinde (İngilizce yoksa Türkçe)."""
        from orbis.i18n import language  # noqa: PLC0415

        lang = lang or language()
        return _load_errors(self.data_dir, lang).get(code.upper())


def _lang(lang: str | None) -> str:
    if lang:
        return lang
    from orbis.i18n import language  # noqa: PLC0415

    return language()


def _entry(tool: str, doc: ParamDoc, lang: str) -> ParamEntry:
    en = doc.en if lang == "en" else None

    def text(field: str) -> str:
        local = getattr(en, field, "") if en is not None else ""
        return str(local or getattr(doc, field))

    if doc.verified is False:
        verified: str | None = "doğrulanmadı" if lang != "en" else "not verified"
    elif doc.verified is None:
        verified = None
    else:
        verified = f"{doc.verified.source} {doc.verified.version}"
    return ParamEntry(
        tool=tool,
        token=doc.token,
        summary=text("summary"),
        details=text("details"),
        takes_value=doc.takes_value,
        risk=doc.risk,
        requires_root=doc.requires_root,
        when_to_use=text("when_to_use"),
        performance=text("performance"),
        see_also=tuple(doc.see_also),
        docs=doc.docs,
        aliases=tuple(doc.aliases),
        forbidden_reason=text("forbidden_reason"),
        since=doc.since,
        until=doc.until,
        verified=verified,
        lang="en" if en is not None and en.summary else "tr",
    )


@cache
def _load_params(tool_dir: Path) -> dict[str, ParamDoc]:
    out: dict[str, ParamDoc] = {}
    pdir = tool_dir / "params"
    if not pdir.is_dir():
        return out
    for f in sorted(pdir.glob("*.yaml")):
        doc = ParamDoc.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))
        out[doc.token] = doc
    return out


@cache
def _aliases(tool_dir: Path) -> dict[str, ParamDoc]:
    return {a: doc for doc in _load_params(tool_dir).values() for a in doc.aliases}


@cache
def _load_errors(data_dir: Path, lang: str = "tr") -> dict[str, ErrorEntry]:
    path = data_dir / "errors.yaml"
    if not path.is_file():
        return {}
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: dict[str, ErrorEntry] = {}
    for code, v in d.items():
        loc = v.get(lang, v) if lang != "tr" else v
        out[code] = ErrorEntry(
            code=code, title=loc["title"], details=loc.get("details", ""), fix=loc.get("fix", "")
        )
    return out
