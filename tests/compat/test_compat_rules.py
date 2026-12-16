"""Karşılaştırıcıların kendisi: kabul ölçütleri (Faz 7 dal 1).

Anlık görüntüden bir SDK adı silinince ya da bir rapor alanının tipi değişince kırıcı fark
bulunur; alan eklemek geçer. Gerçek yüzeyin ve gerçek şemaların kopyası üzerinde."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from tests.compat.surface import schema_breaks, sdk_breaks, sdk_surface

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"


def schema(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return data


# ------------------------------------------------------------------------------- SDK
def test_removing_an_sdk_name_breaks() -> None:
    old = sdk_surface()
    new = copy.deepcopy(old)
    del new["names"]["CommandSpec"]
    assert sdk_breaks(old, new) == ["CommandSpec: orbis.sdk.__all__'dan silindi"]


def test_adding_an_sdk_name_passes() -> None:
    old = sdk_surface()
    new = copy.deepcopy(old)
    new["names"]["new_helper"] = {"kind": "function", "signature": {"params": [], "returns": None}}
    assert sdk_breaks(old, new) == []


def test_signature_changes_break_but_optional_parameters_pass() -> None:
    old = sdk_surface()
    sig = old["names"]["normalize_ip"]["signature"]
    renamed = copy.deepcopy(old)
    renamed["names"]["normalize_ip"]["signature"]["params"][0]["name"] = "ip"
    assert any("parametre silindi: value" in b for b in sdk_breaks(old, renamed))
    required = copy.deepcopy(old)
    required["names"]["normalize_ip"]["signature"]["params"].append(
        {**sig["params"][0], "name": "strict", "kind": "KEYWORD_ONLY"}
    )
    assert any("varsayılanı olmayan yeni parametre" in b for b in sdk_breaks(old, required))
    optional = copy.deepcopy(required)
    optional["names"]["normalize_ip"]["signature"]["params"][-1].update(
        has_default=True, default="False"
    )
    assert sdk_breaks(old, optional) == []


def test_enum_member_and_constant_changes_break() -> None:
    old = sdk_surface()
    new = copy.deepcopy(old)
    del new["names"]["Risk"]["members"]["INTRUSIVE"]
    new["names"]["PLUGIN_API"]["value"] = "2"
    breaks = sdk_breaks(old, new)
    assert any(b.startswith("Risk.INTRUSIVE") for b in breaks)
    assert any(b.startswith("PLUGIN_API") for b in breaks)


def test_sdk_version_value_is_not_frozen() -> None:
    old = sdk_surface()
    new = copy.deepcopy(old)
    assert new["names"]["SDK_VERSION"]["value"] is None  # yalnızca varlığı ve tipi
    new["names"]["SDK_VERSION"]["type"] = "int"
    assert sdk_breaks(old, new)


# ------------------------------------------------------------------------------- rapor
def _summary(s: dict[str, Any]) -> dict[str, Any]:
    node: dict[str, Any] = s["$defs"]["Summary"]
    return node


def test_changing_a_report_field_type_breaks() -> None:
    old = schema("report-v1.json")
    new = copy.deepcopy(old)
    _summary(new)["properties"]["hosts"] = {"type": "string", "title": "Hosts"}
    assert schema_breaks(old, new) == ["$.summary.hosts: tip genişledi ['integer'] → ['string']"]


def test_removing_a_report_field_or_making_it_nullable_breaks() -> None:
    old = schema("report-v1.json")
    removed = copy.deepcopy(old)
    del _summary(removed)["properties"]["hosts"]
    _summary(removed)["required"].remove("hosts")
    assert "$.summary.hosts: alan silindi" in schema_breaks(old, removed)
    nullable = copy.deepcopy(old)
    _summary(nullable)["properties"]["hosts"] = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
    assert any("tip genişledi" in b for b in schema_breaks(old, nullable))


def test_adding_a_report_field_passes() -> None:
    old = schema("report-v1.json")
    new = copy.deepcopy(old)
    _summary(new)["properties"]["ornek_yeni_alan"] = {"type": "integer"}
    assert schema_breaks(old, new) == []


# ------------------------------------------------------------------------------- CLI ve manifest
@pytest.mark.parametrize("name", sorted(p.name for p in SCHEMAS.glob("cli-*.json")))
def test_cli_schema_field_removal_breaks_and_addition_passes(name: str) -> None:
    old = schema(name)
    text = json.dumps(old)
    added = json.loads(
        text.replace('"properties": {', '"properties": {"yeni_alan": {"type": "string"}, ', 1)
    )
    assert schema_breaks(old, added) == []
    removed_field = copy.deepcopy(old)
    for path_hit in _first_props(removed_field):
        first = next(iter(path_hit))
        del path_hit[first]
        break
    assert any("alan silindi" in b for b in schema_breaks(old, removed_field))


def _first_props(node: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if isinstance(node.get("properties"), dict) and node["properties"]:
            out.append(node["properties"])
        for v in node.values():
            out += _first_props(v)
    elif isinstance(node, list):
        for v in node:
            out += _first_props(v)
    return out


def test_manifest_new_required_field_breaks_new_optional_passes() -> None:
    old = schema("plugin-manifest-v1.json")
    optional = copy.deepcopy(old)
    optional["properties"]["ornek_izinler"] = {"type": "array", "items": {"type": "string"}}
    assert schema_breaks(old, optional, direction="input") == []
    required = copy.deepcopy(optional)
    required["required"].append("ornek_izinler")
    assert schema_breaks(old, required, direction="input") == ["$.ornek_izinler: yeni zorunlu alan"]
