"""Plugin sınırını geçen verinin JSON biçimi ("host'a hazır" sözleşme, SDK015).

``plugin_api`` "1" bir plugin'in ayrı bir süreçte çalıştırılabileceğini taahhüt eder (ADR-010,
v1.1): ``build()``'in döndürdüğü ``CommandSpec`` ve ``parse()``'ın gözlemleri JSON'a gidip
aynen geri gelebilmelidir. Bu modül o biçimi tanımlar; ``orbis plugin test`` (SDK015) her profilin
komutunu ve her fixture'ın gözlemlerini bu biçimden geçirip karşılaştırır.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from orbis.adapters.base import CommandSpec, OutputFile
from orbis.core.models.enums import Risk, TestType
from orbis.core.models.observation import Observation


def spec_to_wire(spec: CommandSpec) -> dict[str, Any]:
    return {
        "tool_id": spec.tool_id,
        "argv": list(spec.argv),
        "targets": list(spec.targets),
        "test_type": spec.test_type.value,
        "outputs": [
            {"role": o.role, "path": str(o.path), "parser": o.parser} for o in spec.outputs
        ],
        "timeout_s": spec.timeout_s,
        "risk": spec.risk.value,
        "requires_root": spec.requires_root,
        "ports": spec.ports,
        "raw_args": list(spec.raw_args),
        "env_overrides": dict(spec.env_overrides),
        "url_pins": [list(p) for p in spec.url_pins],
    }


def spec_from_wire(data: dict[str, Any]) -> CommandSpec:
    return CommandSpec(
        tool_id=data["tool_id"],
        argv=tuple(data["argv"]),
        targets=tuple(data["targets"]),
        test_type=TestType(data["test_type"]),
        outputs=tuple(OutputFile(o["role"], Path(o["path"]), o["parser"]) for o in data["outputs"]),
        timeout_s=data["timeout_s"],
        risk=Risk(data["risk"]),
        requires_root=data["requires_root"],
        ports=data["ports"],
        raw_args=tuple(data["raw_args"]),
        env_overrides=dict(data["env_overrides"]),
        url_pins=tuple((a, b) for a, b in data["url_pins"]),
    )


def observation_to_wire(obs: Observation) -> dict[str, Any]:
    return {
        "type": obs.type,
        "subject_key": obs.subject_key,
        "attributes": obs.attributes,
        "locator": obs.locator,
        "parser_id": obs.parser_id,
        "observed_at": obs.observed_at.isoformat() if obs.observed_at else None,
        "meta": obs.meta,
    }


def observation_from_wire(data: dict[str, Any]) -> Observation:
    at = data.get("observed_at")
    return Observation(
        type=data["type"],
        subject_key=data["subject_key"],
        attributes=data["attributes"],
        locator=data["locator"],
        parser_id=data["parser_id"],
        observed_at=datetime.fromisoformat(at) if at else None,
        meta=data.get("meta") or {},
    )


def _through_json(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = json.loads(json.dumps(data, ensure_ascii=False, allow_nan=False))
    return out


def spec_roundtrip_problem(spec: CommandSpec) -> str | None:
    """``None``: komut JSON'a gidip aynen geri geliyor. Aksi hâlde ilk sorun."""
    try:
        back = spec_from_wire(_through_json(spec_to_wire(spec)))
    except (TypeError, ValueError, KeyError) as exc:
        return f"{type(exc).__name__}: {exc}"
    if back != spec:
        diff = [k for k, v in spec_to_wire(spec).items() if spec_to_wire(back)[k] != v]
        return "alanlar: " + ", ".join(diff or ["?"])
    return None


def observation_roundtrip_problem(obs: Observation) -> str | None:
    try:
        back = observation_from_wire(_through_json(observation_to_wire(obs)))
    except (TypeError, ValueError, KeyError) as exc:
        return f"{type(exc).__name__}: {exc}"
    if back != obs:
        return f"{obs.type}/{obs.subject_key}"
    return None
