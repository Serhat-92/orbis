"""Uyumluluk anlık görüntüleri ve karşılaştırma kuralları (docs/stability.md).

Kural: **ekleme serbest; silme ve değiştirme kırar.** Karşılaştırıcılar kırıcı farkların
listesini döndürür; boş liste uyumlu demektir. Anlık görüntüler ``tests/compat/snapshots/``
altındadır ve yalnızca ``ORBIS_UPDATE_SNAPSHOTS=1`` ile yeniden yazılır. Bu dizini değiştiren bir
PR, metninde KIRICI geçen bir ``changelog.d/`` parçası eklemelidir (``scripts/check_breaking.py``).
"""

from __future__ import annotations

import enum
import inspect
import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SNAPSHOTS = Path(__file__).parent / "snapshots"
UPDATE = os.environ.get("ORBIS_UPDATE_SNAPSHOTS") == "1"

# Değeri her sürümde değişen sabitler: yalnızca varlıkları ve tipleri dondurulur.
VOLATILE = frozenset({"SDK_VERSION"})


# ---------------------------------------------------------------------------- anlık görüntü
def load(name: str) -> Any:
    return json.loads((SNAPSHOTS / name).read_text(encoding="utf-8"))


def save(name: str, data: Any) -> None:
    path = SNAPSHOTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def snapshot_or_update(name: str, current: Any) -> Any:
    """Güncelleme modunda anlık görüntüyü yazar; her durumda karşılaştırılacak eski değeri verir.
    Anlık görüntü yoksa test düşer (CI'da sessizce oluşturulup geçmesin)."""
    if UPDATE:
        save(name, current)
    if not (SNAPSHOTS / name).exists():
        raise AssertionError(
            f"anlık görüntü yok: tests/compat/snapshots/{name} "
            "(ORBIS_UPDATE_SNAPSHOTS=1 pytest tests/compat ile oluşturun)"
        )
    return load(name)


# ---------------------------------------------------------------------------- SDK yüzeyi
def _param(p: inspect.Parameter) -> dict[str, Any]:
    return {
        "name": p.name,
        "kind": p.kind.name,
        "default": None if p.default is inspect.Parameter.empty else repr(p.default),
        "has_default": p.default is not inspect.Parameter.empty,
        "annotation": None if p.annotation is inspect.Parameter.empty else str(p.annotation),
    }


def signature(obj: Any) -> dict[str, Any] | None:
    try:
        sig = inspect.signature(obj)
    except (TypeError, ValueError):
        return None
    ret = sig.return_annotation
    return {
        "params": [_param(p) for p in sig.parameters.values()],
        "returns": None if ret is inspect.Signature.empty else str(ret),
    }


def _members(cls: type) -> dict[str, Any]:
    """Sınıfın herkese açık üyeleri: orbis'te tanımlananlar (kalıtılanlar dahil). Python'un
    yerleşik tabanlarından gelenler (``Exception.add_note`` …) sürüme göre değiştiği için alınmaz."""
    out: dict[str, Any] = {}
    for name in sorted(dir(cls)):
        if name.startswith("_"):
            continue
        owner = next((k for k in cls.__mro__ if name in vars(k)), None)
        if owner is None or not owner.__module__.startswith("orbis"):
            continue
        raw = inspect.getattr_static(cls, name)
        if isinstance(raw, property):
            out[name] = {"kind": "property"}
        elif isinstance(raw, staticmethod | classmethod) or inspect.isfunction(raw):
            out[name] = {"kind": "method", "signature": signature(getattr(cls, name))}
        else:
            out[name] = {"kind": "attribute", "type": type(raw).__name__}
    return out


def describe(name: str, obj: Any) -> dict[str, Any]:
    if inspect.isclass(obj) and issubclass(obj, enum.Enum):
        return {"kind": "enum", "members": {m.name: m.value for m in obj}}
    if inspect.isclass(obj):
        return {"kind": "class", "init": signature(obj), "members": _members(obj)}
    if callable(obj):
        return {"kind": "function", "signature": signature(obj)}
    value = None if name in VOLATILE else json.loads(json.dumps(obj, default=repr))
    return {"kind": "constant", "type": type(obj).__name__, "value": value}


def sdk_surface() -> dict[str, Any]:
    from orbis import sdk

    return {
        "plugin_api": sdk.PLUGIN_API,
        "names": {n: describe(n, getattr(sdk, n)) for n in sorted(sdk.__all__)},
    }


def _signature_breaks(
    where: str, old: dict[str, Any] | None, new: dict[str, Any] | None
) -> list[str]:
    if old is None:
        return []
    if new is None:
        return [f"{where}: imza okunamıyor"]
    out: list[str] = []
    if old["returns"] != new["returns"]:
        out.append(f"{where}: dönüş tipi {old['returns']} → {new['returns']}")
    new_params = {p["name"]: p for p in new["params"]}
    old_names = [p["name"] for p in old["params"]]
    for p in old["params"]:
        q = new_params.get(p["name"])
        if q is None:
            out.append(f"{where}: parametre silindi: {p['name']}")
            continue
        for key in ("kind", "annotation", "has_default", "default"):
            if p[key] != q[key]:
                out.append(f"{where}: parametre {p['name']} {key}: {p[key]} → {q[key]}")
    positional = ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD")
    old_pos = [p["name"] for p in old["params"] if p["kind"] in positional]
    new_pos = [p["name"] for p in new["params"] if p["kind"] in positional]
    if new_pos[: len(old_pos)] != old_pos:
        out.append(f"{where}: konumsal parametre sırası {old_pos} → {new_pos}")
    for q in new["params"]:
        extra = q["name"] not in old_names
        if extra and not q["has_default"] and q["kind"] not in ("VAR_POSITIONAL", "VAR_KEYWORD"):
            out.append(f"{where}: varsayılanı olmayan yeni parametre: {q['name']}")
    return out


def sdk_breaks(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    out: list[str] = []
    if old["plugin_api"] != new["plugin_api"]:
        out.append(f"plugin_api {old['plugin_api']} → {new['plugin_api']}")
    for name, o in old["names"].items():
        n = new["names"].get(name)
        if n is None:
            out.append(f"{name}: orbis.sdk.__all__'dan silindi")
            continue
        if o["kind"] != n["kind"]:
            out.append(f"{name}: tür {o['kind']} → {n['kind']}")
            continue
        if o["kind"] == "enum":
            for member, value in o["members"].items():
                if n["members"].get(member, object()) != value:
                    out.append(f"{name}.{member}: silindi ya da değeri değişti")
        elif o["kind"] == "constant":
            if o["type"] != n["type"] or o["value"] != n["value"]:
                out.append(f"{name}: sabit {o['type']}={o['value']} → {n['type']}={n['value']}")
        elif o["kind"] == "function":
            out += _signature_breaks(name, o["signature"], n["signature"])
        else:
            out += _signature_breaks(f"{name}()", o["init"], n["init"])
            for member, m in o["members"].items():
                nm = n["members"].get(member)
                if nm is None:
                    out.append(f"{name}.{member}: silindi")
                elif m["kind"] != nm["kind"]:
                    out.append(f"{name}.{member}: tür {m['kind']} → {nm['kind']}")
                elif m["kind"] == "method":
                    out += _signature_breaks(f"{name}.{member}", m["signature"], nm["signature"])
    return out


# ---------------------------------------------------------------------------- JSON şeması
class _View:
    """Bir şema düğümünün (``$ref``, ``anyOf``/``oneOf``/``allOf`` açılmış) birleşik görünümü."""

    def __init__(self, root: dict[str, Any], nodes: Iterable[Any]) -> None:
        self.types: set[str] = set()
        self.enum: set[str] | None = None
        self.props: dict[str, list[Any]] = {}
        self.required: set[str] | None = None
        self.items: list[Any] = []
        self.formats: set[str] = set()
        self.patterns: set[str] = set()
        self.any = False
        seen: set[int] = set()
        for node in nodes:
            self._add(root, node, seen)

    def _add(self, root: dict[str, Any], node: Any, seen: set[int]) -> None:
        if node is True or node == {}:
            self.any = True
            return
        if not isinstance(node, dict) or id(node) in seen:
            return
        seen.add(id(node))
        if "$ref" in node:
            target: Any = root
            for part in node["$ref"].removeprefix("#/").split("/"):
                target = target[part]
            self._add(root, target, seen)
        for key in ("anyOf", "oneOf", "allOf"):
            for sub in node.get(key, ()):
                self._add(root, sub, seen)
        t = node.get("type")
        if isinstance(t, str):
            self.types.add(t)
        elif isinstance(t, list):
            self.types.update(t)
        values = node.get("enum", [node["const"]] if "const" in node else None)
        if values is not None:
            self.enum = (self.enum or set()) | {json.dumps(v) for v in values}
            self.types.update(_json_type(v) for v in values)
        if "format" in node:
            self.formats.add(node["format"])
        if "pattern" in node:
            self.patterns.add(node["pattern"])
        if "properties" in node:
            for k, v in node["properties"].items():
                self.props.setdefault(k, []).append(v)
            req = set(node.get("required", ()))
            self.required = req if self.required is None else self.required & req
        if "items" in node:
            self.items.append(node["items"])


def _branches(root: dict[str, Any], node: Any, union: str) -> list[Any]:
    while isinstance(node, dict) and "$ref" in node and len(node) == 1:
        target: Any = root
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return list(node.get(union, ())) if isinstance(node, dict) else []


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def schema_breaks(
    old: dict[str, Any], new: dict[str, Any], *, direction: str = "output"
) -> list[str]:
    """``old`` → ``new`` kırıcı farklar.

    ``output`` (rapor, CLI): üretici biziz, okuyan dış betik. Alan silinemez, her zaman olan alan
    isteğe bağlı olamaz, tip genişleyemez (ör. ``null`` olabilir hâle gelmek), biçim değişemez.
    ``input`` (manifest): yazan dış plugin. Alan silinemez, yeni zorunlu alan eklenemez, tip
    daralamaz. Her iki yönde de enum değeri silinemez; yeni alan ve yeni enum değeri serbesttir.
    """
    out: list[str] = []
    _compare(old, [old], new, [new], "$", direction, out, set())
    return out


def _compare(
    old_root: dict[str, Any],
    old_nodes: list[Any],
    new_root: dict[str, Any],
    new_nodes: list[Any],
    path: str,
    direction: str,
    out: list[str],
    seen: set[str],
) -> None:
    key = path + "|" + json.dumps(old_nodes, sort_keys=True)[:200]
    if key in seen or path.count(".") > 40:
        return
    seen.add(key)
    # Ayrı biçimler (ör. scan: önizleme | sonuç; assets list: dört tür) kol kol karşılaştırılır;
    # birleşik görünümde bir kolun alanı ötekinde varsa silinmesi gözden kaçardı.
    if len(old_nodes) == 1 and len(new_nodes) == 1:
        for union in ("oneOf", "anyOf"):
            ob, nb = (
                _branches(old_root, old_nodes[0], union),
                _branches(new_root, new_nodes[0], union),
            )
            if ob and len(nb) < len(ob):
                out.append(f"{path}: {union} kolu silindi ({len(ob)} → {len(nb)})")
            if ob and len(ob) == len(nb):
                for i, (a, b) in enumerate(zip(ob, nb, strict=True)):
                    _compare(old_root, [a], new_root, [b], f"{path}<{i}>", direction, out, seen)
    o, n = _View(old_root, old_nodes), _View(new_root, new_nodes)
    if not o.any:
        if n.any and direction == "output":
            out.append(f"{path}: tip kısıtı kaldırıldı")
        elif direction == "output" and not n.types <= o.types:
            out.append(f"{path}: tip genişledi {sorted(o.types)} → {sorted(n.types)}")
        elif direction == "input" and not o.types <= n.types and not n.any:
            out.append(f"{path}: tip daraldı {sorted(o.types)} → {sorted(n.types)}")
    if o.enum is not None and n.enum is not None and not o.enum <= n.enum:
        out.append(f"{path}: enum değeri silindi {sorted(o.enum - n.enum)}")
    if o.formats != n.formats or o.patterns != n.patterns:
        out.append(
            f"{path}: biçim {sorted(o.formats | o.patterns)} → {sorted(n.formats | n.patterns)}"
        )
    for name, sub in o.props.items():
        if name not in n.props:
            out.append(f"{path}.{name}: alan silindi")
            continue
        was = o.required is not None and name in o.required
        now = n.required is not None and name in n.required
        if direction == "output" and was and not now:
            out.append(f"{path}.{name}: her zaman vardı, artık isteğe bağlı")
        _compare(old_root, sub, new_root, n.props[name], f"{path}.{name}", direction, out, seen)
    if direction == "input":
        for name in sorted(set(n.required or ()) - set(o.required or ())):
            out.append(f"{path}.{name}: yeni zorunlu alan")
    if o.items:
        if not n.items:
            out.append(f"{path}[]: dizi öğe şeması kaldırıldı")
        else:
            _compare(old_root, o.items, new_root, n.items, f"{path}[]", direction, out, seen)
