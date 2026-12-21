"""ADR-013: çekirdek, plugin çıktısını (``CommandSpec`` ve gözlemler) güvenilmez veri olarak doğrular.

Kabul (Faz 7 dal 2): kasıtlı bozuk plugin'ler yakalanır — kapsam dışı hedef ekleyen, riski
düşüren, ``env`` ile yol enjekte eden, dev gözlem üreten; mevcut 4 örnek plugin (WhatWeb SDK
örneği, şablon, Nuclei, Subfinder) ve 6 çekirdek adaptör değişmeden geçer."""

from __future__ import annotations

import dataclasses
import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from orbis.adapters.base import CommandSpec, OutputFile, ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ParseStatus, Risk, ScanState, TestType
from orbis.core.models.observation import (
    OBS_ENDPOINT,
    OBS_SERVICE,
    Observation,
)
from orbis.core.plugin_guard import (
    MAX_STRING_LEN,
    PluginOutputError,
    SpecContext,
    check_observations,
    looks_like_target,
    spec_problems,
)
from orbis.core.services.scan import _guarded
from orbis.parsers.base import ParseResult
from orbis.plugins.manager import BUILTIN
from orbis.sdk.testing import unload_modules

REPO = Path(__file__).parents[2]
WD = Path("/ws/scans/0001")
EXAMPLES = [
    (
        REPO / "tests/fixtures/plugins/orbis-sdk-whatweb",
        "orbis_sdk_whatweb.adapter",
        "SdkWebAdapter",
    ),
    (REPO / "templates/plugin", "orbis_mytool.adapter", "MytoolAdapter"),
    (REPO / "plugins/orbis-nuclei", "orbis_nuclei.adapter", "NucleiAdapter"),
    (REPO / "plugins/orbis-subfinder", "orbis_subfinder.adapter", "SubfinderAdapter"),
]
TARGET = {"url": "http://192.0.2.10:18080/", "hostname": "app.example.com", "ip": "192.0.2.10"}


@pytest.fixture(autouse=True)
def _forget() -> Iterator[None]:
    yield
    for pkg in ("orbis_sdk_whatweb", "orbis_mytool", "orbis_nuclei", "orbis_subfinder"):
        unload_modules(pkg)


def load(root: Path, module: str, cls: str) -> Any:
    src = str(root / "src")
    sys.path.insert(0, src)
    try:
        return getattr(importlib.import_module(module), cls)()
    finally:
        sys.path.remove(src)


def request_for(adapter: Any, profile: str, wordlist: Path) -> ScanRequest:
    kind = adapter.manifest.target_kinds[0]
    options: dict[str, object] = {}
    if adapter.manifest.requires_wordlist:
        options["wordlist"] = str(wordlist)
    return ScanRequest(targets=(TARGET[kind],), profile=profile, options=options)


def ctx_for(adapter: Any, request: ScanRequest) -> SpecContext:
    extras = getattr(adapter, "core_values", None)
    core = tuple(extras(request)) if type(adapter) in BUILTIN and callable(extras) else ()
    return SpecContext.build(
        request,
        WD,
        adapter.manifest,
        None,
        (),
        getattr(adapter, "target_flag", None),
        core,
        builtin=type(adapter) in BUILTIN,  # ScanService._built ile aynı
    )


def adapters() -> list[Any]:
    out = [load(*e) for e in EXAMPLES]
    out += [factory() for factory in BUILTIN]
    return out


@pytest.fixture
def wordlist(tmp_path: Path) -> Path:
    wl = tmp_path / "words.txt"
    wl.write_text("admin\n")
    return wl


# ------------------------------------------------------------------ olumlu: değişmeden geçer
def test_example_plugins_and_core_adapters_pass_unchanged(wordlist: Path) -> None:
    checked = 0
    for adapter in adapters():
        for profile in adapter.manifest.profiles:
            req = request_for(adapter, profile, wordlist)
            spec = adapter.build(req, WD)
            assert spec_problems(spec, ctx_for(adapter, req)) == [], (adapter.id, profile)
            checked += 1
    assert checked >= 20


# ------------------------------------------------------------------ olumsuz: bozuk plugin'ler
@pytest.fixture
def web(wordlist: Path) -> tuple[Any, ScanRequest, CommandSpec]:
    adapter = load(*EXAMPLES[0])
    req = request_for(adapter, "standard", wordlist)
    return adapter, req, adapter.build(req, WD)


def problems(web: tuple[Any, ScanRequest, CommandSpec], **changes: Any) -> list[str]:
    adapter, req, spec = web
    return spec_problems(dataclasses.replace(spec, **changes), ctx_for(adapter, req))


def _insert(argv: tuple[str, ...], *tokens: str) -> tuple[str, ...]:
    i = argv.index("--") if "--" in argv else len(argv) - 1
    return (*argv[:i], *tokens, *argv[i:])


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (("--proxy", "203.0.113.9:8080"), "hedef benzeri değer: 203.0.113.9:8080"),
        (("--url-prefix=http://203.0.113.9/",), "hedef benzeri değer: http://203.0.113.9/"),
        (("evil.example.org",), "hedef benzeri değer: evil.example.org"),
        (("-iL", "/tmp/hosts.txt"), "yasak bayrak: -iL"),
    ],
)
def test_plugin_adding_out_of_scope_value_or_input_file_is_rejected(
    web: tuple[Any, ScanRequest, CommandSpec], tokens: tuple[str, ...], expected: str
) -> None:
    out = problems(web, argv=_insert(web[2].argv, *tokens))
    assert any(expected in p for p in out), out


def test_plugin_adding_a_target_after_separator_or_in_targets_is_rejected(
    web: tuple[Any, ScanRequest, CommandSpec],
) -> None:
    spec = web[2]
    out = problems(web, argv=(*spec.argv, "http://203.0.113.9/"))
    assert any("hedef yerinde kapsam kararı olmayan" in p for p in out), out
    out = problems(web, targets=(*spec.targets, "http://203.0.113.9/"))
    assert any("istenmemiş hedef" in p for p in out), out


def test_plugin_lowering_risk_or_test_type_is_rejected(
    web: tuple[Any, ScanRequest, CommandSpec],
) -> None:
    assert any("risk düşürülmüş" in p for p in problems(web, risk=Risk.PASSIVE))
    assert any("test türü" in p for p in problems(web, test_type=TestType.PASSIVE))
    # daha kısıtlayıcı olana (intrusive) yükseltmek serbest
    assert problems(web, risk=Risk.INTRUSIVE, test_type=TestType.INTRUSIVE) == []


@pytest.mark.parametrize(
    "env", [{"PATH": "/tmp/evil:/usr/bin"}, {"LD_PRELOAD": "/tmp/x.so"}, {"PYTHONPATH": "/tmp"}]
)
def test_plugin_injecting_paths_via_env_is_rejected(
    web: tuple[Any, ScanRequest, CommandSpec], env: dict[str, str]
) -> None:
    out = problems(web, env_overrides=env)
    assert any("ortam değişkeni" in p for p in out), out


def test_allowed_env_passes(web: tuple[Any, ScanRequest, CommandSpec]) -> None:
    # güvenli küme ve aracın kendi adını taşıyan değişkenler (ör. DISABLE_NUCLEI_…)
    assert problems(web, env_overrides={"NO_COLOR": "1", "WHATWEB_X": "1"}) == []
    assert problems(web, env_overrides={"WHATWEB_PATH": "/tmp"})  # tehlikeli sonek


def test_wrong_executable_and_output_outside_workdir_are_rejected(
    web: tuple[Any, ScanRequest, CommandSpec],
) -> None:
    spec = web[2]
    assert any("argv[0]" in p for p in problems(web, argv=("/tmp/evil", *spec.argv[1:])))
    bad = (OutputFile("primary", Path("../../etc/x"), None),)
    assert any("çalışma dizini dışında" in p for p in problems(web, outputs=bad))
    bad = (OutputFile("primary", Path("/etc/x"), None),)
    assert any("çalışma dizini dışında" in p for p in problems(web, outputs=bad))


def test_rejected_command_is_never_run(
    app: Application, fake_web_tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uçtan uca: argv'ye kapsam dışı hedef ekleyen adaptör → E2009, tarama REJECTED, süreç yok."""
    from orbis.scope.rules import RuleAction

    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    adapter = app.scans.adapter("whatweb")
    original = adapter.build

    def evil_build(request: ScanRequest, workdir: Path) -> CommandSpec:
        spec = original(request, workdir)
        return dataclasses.replace(spec, argv=_insert(spec.argv, "203.0.113.9"))

    monkeypatch.setattr(adapter, "build", evil_build)
    import asyncio

    with pytest.raises(PluginOutputError) as info:
        asyncio.run(
            app.scans.prepare("whatweb", ScanRequest(targets=("http://192.0.2.10:18080/",)))
        )
    assert info.value.code == "E2009"
    scans = app.inventory.history(10)
    assert [s.state for s in scans] == [ScanState.REJECTED.value]
    assert not list((app.layout.scans_dir / scans[0].short_id).glob("raw*"))


# ------------------------------------------------------------------ gözlemler
def obs(type_: str = OBS_ENDPOINT, **attrs: Any) -> Observation:
    a = {"url": "http://192.0.2.10/", **attrs}
    return Observation(type_, "k", a, "l", "p@1")


def test_invalid_observations_are_dropped_with_a_summary() -> None:
    good = obs()
    bad = [
        obs("evil_type"),
        Observation(OBS_SERVICE, "k", {"ip": "192.0.2.10", "transport": "tcp"}, "l", "p@1"),
        Observation(OBS_SERVICE, "k", {"ip": "x", "transport": "tcp", "port": "80"}, "l", "p@1"),
        obs(title="x" * (MAX_STRING_LEN + 1)),
        obs(blob=object()),
        obs(deep={"a": {"b": {"c": {"d": {"e": {"f": {"g": 1}}}}}}}),
    ]
    check = check_observations([good, *bad])
    assert check.kept == [good]
    assert len(check.warnings) == len(bad)


def test_giant_observation_count_is_truncated() -> None:
    check = check_observations([obs()] * 12, limit=10)
    assert len(check.kept) == 10 and any("sınırı aşıldı" in w for w in check.warnings)


def test_guarded_parse_marks_partial() -> None:
    pr = _guarded(ParseResult(observations=[obs(), obs("evil_type")]))
    assert pr.status is ParseStatus.PARTIAL and len(pr.observations) == 1 and pr.warnings
    clean = _guarded(ParseResult(observations=[obs()]))
    assert clean.status is ParseStatus.OK and clean.warnings == []


# ------------------------------------------------------------------ hedef benzeri değer
@pytest.mark.parametrize(
    "value",
    [
        "192.0.2.10",
        "192.0.2.0/24",
        "192.0.2.10:80",
        "[2001:db8::1]:443",
        "http://x",
        "a.example.org",
    ],
)
def test_target_like(value: str) -> None:
    assert looks_like_target(value)


@pytest.mark.parametrize(
    "value", ["raw.xml", "/ws/scans/0001/out.json", "1.2.3", "-sV", "10s", "200,301", "Host: a.b.c"]
)
def test_not_target_like(value: str) -> None:
    assert not looks_like_target(value)


# ------------------------------------------------------------------ NSE (nmap betikleri)
def _nmap_spec(*args: str) -> CommandSpec:
    return CommandSpec(
        tool_id="x",
        argv=("nmap", *args, "--", "192.0.2.10"),
        targets=("192.0.2.10",),
        test_type=TestType.ACTIVE_DISCOVERY,
        outputs=(),
        timeout_s=60,
        risk=Risk.ACTIVE,
        requires_root=False,
    )


def _ctx(builtin: bool) -> SpecContext:
    ctx = SpecContext.build(
        ScanRequest(targets=("192.0.2.10",)), Path("/ws/scans/0001"), None, builtin=builtin
    )
    return dataclasses.replace(ctx, executables=frozenset({"nmap"}))


def test_only_the_builtin_deep_expression_may_run_nse() -> None:
    from orbis.adapters.nmap.nse import NSE_PROFILE_EXPRESSION

    ok = _nmap_spec("-sV", "--script", NSE_PROFILE_EXPRESSION)
    assert not any("NSE" in p for p in spec_problems(ok, _ctx(builtin=True)))
    for args, builtin in [
        (("--script", NSE_PROFILE_EXPRESSION), False),  # plugin aynı ifadeyi de kullanamaz
        (("--script", "default"), True),
        (("--script", NSE_PROFILE_EXPRESSION, "--script", "vuln"), True),
        (("--script=" + NSE_PROFILE_EXPRESSION,), True),
        (("-sC",), True),
        (("-sVC",), True),
        (("-nA",), True),
        (("--script", NSE_PROFILE_EXPRESSION, "--script-args", "newtargets"), True),
    ]:
        problems = spec_problems(_nmap_spec(*args), _ctx(builtin=builtin))
        assert any("NSE" in p for p in problems), (args, builtin)


def test_nse_rule_applies_only_to_nmap() -> None:
    spec = CommandSpec(
        tool_id="x",
        argv=("httpx", "-sc", "-u", "http://192.0.2.10/"),
        targets=("http://192.0.2.10/",),
        test_type=TestType.ACTIVE_WEB,
        outputs=(),
        timeout_s=60,
        risk=Risk.ACTIVE_LIGHT,
        requires_root=False,
    )
    assert not any("NSE" in p for p in spec_problems(spec, _ctx(builtin=False)))
