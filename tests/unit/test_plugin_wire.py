"""Plugin sınırının JSON biçimi (SDK015, "host'a hazır" sözleşme)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from pathlib import Path

from orbis.adapters.base import CommandSpec, OutputFile
from orbis.core.models.enums import Risk, TestType
from orbis.core.models.observation import Observation
from orbis.plugins.wire import (
    observation_roundtrip_problem,
    spec_roundtrip_problem,
)

SPEC = CommandSpec(
    tool_id="x",
    argv=("x", "-a", "--", "http://192.0.2.10/"),
    targets=("http://192.0.2.10/",),
    test_type=TestType.ACTIVE_WEB,
    outputs=(OutputFile("primary", Path("raw.json"), "x_json@1"),),
    timeout_s=60,
    risk=Risk.ACTIVE_LIGHT,
    requires_root=False,
    ports="80",
    raw_args=("-a",),
    env_overrides={"NO_COLOR": "1"},
    url_pins=(("http://192.0.2.10", "http://app.example.com"),),
)


def test_spec_roundtrips_and_detects_non_json_values() -> None:
    assert spec_roundtrip_problem(SPEC) is None
    assert spec_roundtrip_problem(dataclasses.replace(SPEC, ports=frozenset({"80"}))) is not None  # type: ignore[arg-type]
    assert spec_roundtrip_problem(dataclasses.replace(SPEC, timeout_s=float("nan"))) is not None  # type: ignore[arg-type]


def test_observation_roundtrips_and_detects_lossy_values() -> None:
    at = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    good = Observation("endpoint", "k", {"url": "http://x/", "params": ["a"]}, "l", "p@1", at)
    assert observation_roundtrip_problem(good) is None
    tupled = Observation("endpoint", "k", {"url": "http://x/", "params": ("a",)}, "l", "p@1")
    assert observation_roundtrip_problem(tupled) is not None  # tuple JSON'da listeye döner
    odd = Observation("endpoint", "k", {"url": "http://x/", "seen": at}, "l", "p@1")
    assert observation_roundtrip_problem(odd) is not None  # datetime JSON değil
