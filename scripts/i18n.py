"""orbis çeviri kataloğu araçları (bağımlılıksız; GNU gettext veya Babel gerekmez).

    python scripts/i18n.py update    # _()/N_()/ngettext()/pgettext() ve kural dosyası metinleri
    python scripts/i18n.py compile   # en.po → orbis.mo (deterministik)
    python scripts/i18n.py check     # eksik çeviri, f-string, eski .mo → çıkış 1

Kaynak dil Türkçedir; msgid Türkçe metnin kendisidir.
"""

from __future__ import annotations

import ast
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "orbis"
PO = SRC / "locale" / "en" / "LC_MESSAGES" / "orbis.po"
MO = PO.with_suffix(".mo")
HEADER = (
    "Project-Id-Version: orbis\n"
    "Language: en\n"
    "MIME-Version: 1.0\n"
    "Content-Type: text/plain; charset=UTF-8\n"
    "Content-Transfer-Encoding: 8bit\n"
    "Plural-Forms: nplurals=2; plural=(n != 1);\n"
)
MARKERS = {"_", "N_"}
CONTEXT_SEP = "\x04"  # GNU gettext: msgctxt + EOT + msgid
# Kural dosyalarındaki kullanıcıya gösterilen metinler (gösterimde i18n.translate ile çevrilir)
RULE_TEXTS = {
    "rules/suggestions.yaml": (("suggest", "reason"),),
    "rules/findings.yaml": (("title",), ("description",)),
}


@dataclass
class Entry:
    msgid: str
    plural: str | None = None
    msgstr: list[str] = field(default_factory=lambda: [""])
    refs: list[str] = field(default_factory=list)
    context: str | None = None

    @property
    def key(self) -> str:
        base = self.msgid if self.plural is None else f"{self.msgid}\x00{self.plural}"
        return base if self.context is None else f"{self.context}{CONTEXT_SEP}{base}"

    @property
    def translated(self) -> bool:
        return all(s.strip() for s in self.msgstr)


# ------------------------------------------------------------------ çıkarma
@dataclass
class Problem:
    where: str
    message: str


def _command_docstrings(tree: ast.Module, rel: str) -> list[tuple[str, int]]:
    """CLI komutlarının yardımı docstring'leridir (cli/main.py ``_localize_help`` çevirir):
    ``@x.command(...)``/``@x.callback(...)`` ile süslenen veya adı ``*_command`` olan fonksiyonlar."""
    if not rel.startswith("orbis/cli/"):
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        decorated = any(
            isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and d.func.attr in {"command", "callback"}
            for d in node.decorator_list
        )
        doc = ast.get_docstring(node)  # inspect.cleandoc ile aynı temizlik
        if doc and (decorated or node.name.endswith("_command")):
            out.append((doc, node.lineno))
    return out


def extract(src: Path = SRC) -> tuple[dict[str, Entry], list[Problem]]:
    entries: dict[str, Entry] = {}
    problems: list[Problem] = []
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for doc, line in _command_docstrings(tree, rel):
            e = entries.setdefault(doc, Entry(doc))
            e.refs.append(f"{rel}:{line}")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            name = node.func.id
            where = f"{rel}:{node.lineno}"
            if name in MARKERS:
                if len(node.args) != 1 or not _is_str(node.args[0]):
                    problems.append(Problem(where, f"{name}() yalnızca sabit bir metin alır"))
                    continue
                msgid = node.args[0].value  # type: ignore[attr-defined]
                e = entries.setdefault(msgid, Entry(msgid))
            elif name == "pgettext":
                if len(node.args) != 2 or not all(_is_str(a) for a in node.args):
                    problems.append(Problem(where, "pgettext() iki sabit metin alır"))
                    continue
                ctx, msgid = (a.value for a in node.args)  # type: ignore[attr-defined]
                e = entries.setdefault(f"{ctx}{CONTEXT_SEP}{msgid}", Entry(msgid, context=ctx))
            elif name == "ngettext":
                if len(node.args) != 3 or not all(_is_str(a) for a in node.args[:2]):
                    problems.append(Problem(where, "ngettext() iki sabit metin alır"))
                    continue
                s, p = (a.value for a in node.args[:2])  # type: ignore[attr-defined]
                e = entries.setdefault(f"{s}\x00{p}", Entry(s, p, ["", ""]))
            else:
                continue
            if where not in e.refs:
                e.refs.append(where)
    for rel, paths in RULE_TEXTS.items():
        for text, ref in _rule_texts(src / rel.removeprefix("orbis/"), paths):
            e = entries.setdefault(text, Entry(text))
            where = f"orbis/{rel}:{ref}"
            if where not in e.refs:
                e.refs.append(where)
    return entries, problems


def _rule_texts(path: Path, paths: tuple[tuple[str, ...], ...]) -> list[tuple[str, str]]:
    """Kural dosyasından (kural kimliği, metin): ``("suggest", "reason")`` listedeki her
    adımın ``reason``'ı. Çok satırlı metin ``strip`` edilir (gösterimde de öyle)."""
    out: list[tuple[str, str]] = []
    if not path.exists():  # ör. testlerdeki küçük kaynak ağaçları
        return out
    for rule in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
        for keys in paths:
            values: list[object] = [rule]
            for k in keys:
                nxt: list[object] = []
                for v in values:
                    item = v.get(k) if isinstance(v, dict) else None
                    nxt.extend(item if isinstance(item, list) else [item])
                values = nxt
            out += [
                (v.strip(), str(rule["id"])) for v in values if isinstance(v, str) and v.strip()
            ]
    return out


def _is_str(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and bool(node.value)


# ------------------------------------------------------------------ .po okuma/yazma
def _quote(s: str) -> str:
    return (
        '"'
        + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
        + '"'
    )


def _unquote(s: str) -> str:
    body = s.strip()[1:-1]
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, nxt))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _field(name: str, value: str) -> list[str]:
    if "\n" in value.rstrip("\n") or len(value) > 70:
        parts = value.splitlines(keepends=True) or [""]
        return [f'{name} ""'] + [_quote(p) for p in parts]
    return [f"{name} {_quote(value)}"]


def read_po(path: Path = PO) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}
    if not path.exists():
        return entries
    cur: dict[str, str] = {}
    last: str | None = None
    refs: list[str] = []

    def flush() -> None:
        nonlocal cur, refs
        if cur.get("msgid"):
            ctx = cur.get("msgctxt")
            if "msgid_plural" in cur:
                e = Entry(
                    cur["msgid"],
                    cur["msgid_plural"],
                    [cur.get("msgstr[0]", ""), cur.get("msgstr[1]", "")],
                    refs,
                )
            else:
                e = Entry(cur["msgid"], None, [cur.get("msgstr", "")], refs)
            e.context = ctx
            entries[e.key] = e
        cur, refs = {}, []

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            flush()
            last = None
        elif line.startswith("#:"):
            refs.extend(line[2:].split())
        elif line.startswith("#"):
            continue
        elif line.startswith('"'):
            if last is not None:
                cur[last] += _unquote(line)
        else:
            key, _, rest = line.partition(" ")
            cur[key] = _unquote(rest)
            last = key
    flush()
    return entries


def write_po(entries: dict[str, Entry], path: Path = PO) -> None:
    lines = [
        "# orbis — İngilizce arayüz çevirisi (kaynak dil: Türkçe).",
        "# scripts/i18n.py update ile güncellenir; msgstr satırlarını doldurun.",
        'msgid ""',
        'msgstr ""',
        *[_quote(h) for h in HEADER.splitlines(keepends=True)],
        "",
    ]
    for e in entries.values():
        lines.extend(f"#: {r}" for r in e.refs)
        if e.context is not None:
            lines.extend(_field("msgctxt", e.context))
        lines.extend(_field("msgid", e.msgid))
        if e.plural is None:
            lines.extend(_field("msgstr", e.msgstr[0]))
        else:
            lines.extend(_field("msgid_plural", e.plural))
            for i, s in enumerate(e.msgstr):
                lines.extend(_field(f"msgstr[{i}]", s))
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def merge(found: dict[str, Entry], existing: dict[str, Entry]) -> dict[str, Entry]:
    """Kaynakta olmayan girdiler düşer; var olan çeviriler korunur."""
    out: dict[str, Entry] = {}
    for key, e in found.items():
        old = existing.get(key)
        if old is not None:
            e.msgstr = old.msgstr
        out[key] = e
    return out


# ------------------------------------------------------------------ .mo
def compile_mo(entries: dict[str, Entry]) -> bytes:
    """GNU .mo biçimi; anahtarlar sıralı, karma tablosu yok (deterministik)."""
    pairs = {"": HEADER}
    for e in entries.values():
        if e.translated:
            pairs[e.key] = "\x00".join(e.msgstr)
    keys = sorted(pairs)
    ids = [k.encode("utf-8") for k in keys]
    strs = [pairs[k].encode("utf-8") for k in keys]
    n = len(keys)
    header_size = 7 * 4
    orig_table = header_size
    trans_table = orig_table + n * 8
    data_start = trans_table + n * 8
    offsets: list[tuple[int, int]] = []
    blob = b""
    for b in ids + strs:
        offsets.append((len(b), data_start + len(blob)))
        blob += b + b"\x00"
    out = struct.pack("<7I", 0x950412DE, 0, n, orig_table, trans_table, 0, data_start)
    for length, off in offsets:
        out += struct.pack("<2I", length, off)
    return out + blob


# ------------------------------------------------------------------ komutlar
def check() -> list[str]:
    found, problems = extract()
    po = read_po()
    errors = [f"{p.where}: {p.message}" for p in problems]
    for key, e in found.items():
        have = po.get(key)
        if have is None:
            errors.append(f"{e.refs[0]}: katalogda yok: {e.msgid!r} (scripts/i18n.py update)")
        elif not have.translated:
            errors.append(f"{e.refs[0]}: çevrilmemiş: {e.msgid!r}")
    errors.extend(f"eski girdi: {k!r}" for k in po if k not in found)
    if not MO.exists() or MO.read_bytes() != compile_mo(po):
        errors.append(f"{MO.relative_to(ROOT)} güncel değil (scripts/i18n.py compile)")
    return errors


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    if cmd == "update":
        found, problems = extract()
        for p in problems:
            print(f"{p.where}: {p.message}", file=sys.stderr)
        merged = merge(found, read_po())
        write_po(merged)
        missing = sum(not e.translated for e in merged.values())
        print(f"{len(merged)} metin, {missing} çevrilmemiş → {PO.relative_to(ROOT)}")
        return 1 if problems else 0
    if cmd == "compile":
        MO.write_bytes(compile_mo(read_po()))
        print(f"→ {MO.relative_to(ROOT)}")
        return 0
    if cmd == "check":
        errors = check()
        for e in errors:
            print(e, file=sys.stderr)
        return 1 if errors else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
