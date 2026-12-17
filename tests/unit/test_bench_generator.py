"""Sentetik kıyaslama üreteci (scripts/bench/generate.py): tohumlu, belirlenimci, ağsız."""

from __future__ import annotations

import importlib.util
import ipaddress
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

GEN = Path(__file__).parents[2] / "scripts" / "bench" / "generate.py"
BENCH_NET = ipaddress.ip_network("198.18.0.0/15")


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("bench_generate", GEN)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclass modülü bulabilsin
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gen() -> ModuleType:
    return load()


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(root.iterdir())}


def test_same_seed_same_bytes_other_seed_differs(gen: ModuleType, tmp_path: Path) -> None:
    gen.generate("S", 7, tmp_path / "a")
    gen.generate("S", 7, tmp_path / "b")
    gen.generate("S", 8, tmp_path / "c")
    assert snapshot(tmp_path / "a") == snapshot(tmp_path / "b")
    assert snapshot(tmp_path / "a") != snapshot(tmp_path / "c")


def test_only_benchmark_addresses_and_example_names(gen: ModuleType, tmp_path: Path) -> None:
    m = gen.generate("S", 7, tmp_path)
    for f in m["files"]:
        text = (tmp_path / f["file"]).read_text()
        addrs = re.findall(r'addr="([^"]+)"|"host": "([^"]+)"|https?://([^:/"]+)', text)
        assert addrs
        for addr in {a for group in addrs for a in group if a}:
            assert ipaddress.ip_address(addr) in BENCH_NET, addr
        for name in re.findall(r'hostname name="([^"]+)"', text):
            assert name.endswith(".bench.example")


def test_every_file_stays_under_the_observation_cap(gen: ModuleType) -> None:
    from orbis.core.plugin_guard import MAX_OBSERVATIONS

    # nmap: host başına en çok host + ad + 5 servis = 7 gözlem; httpx: kayıt başına 2
    assert gen.NMAP_HOSTS_PER_FILE * 7 < MAX_OBSERVATIONS
    assert gen.HTTPX_RECORDS_PER_FILE * 2 < MAX_OBSERVATIONS
    sizes = gen.SIZES
    assert sizes["L"].hosts * sizes["L"].paths * sizes["L"].rounds * 2 >= 800_000  # ~1M gözlem


def test_manifest_lists_files_in_import_order(gen: ModuleType, tmp_path: Path) -> None:
    m = gen.generate("S", 7, tmp_path)
    on_disk = json.loads((tmp_path / "manifest.json").read_text())
    assert on_disk == m
    assert [f["file"] for f in m["files"]] == sorted(f["file"] for f in m["files"])
    assert {f["tool"] for f in m["files"]} == {"nmap", "httpx"}
