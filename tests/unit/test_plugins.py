"""Faz 6, faz-6/plugin-api: plugin_api sürümleme, güven seviyeleri, yalıtılmış yükleyici, CLI.

Uçtan uca test, gerçek bir harici paketi taklit eder: geçici bir ``site`` dizinine paket kodu
ve ``*.dist-info`` (``METADATA`` + ``entry_points.txt``) yazılır; keşif gerçek
``importlib.metadata`` üzerinden olur.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import socket
import subprocess
import sys
from importlib.metadata import Distribution
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from orbis.adapters.base import ScanRequest
from orbis.adapters.whatweb.adapter import WhatWebAdapter
from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.config import Config
from orbis.core.exceptions import ManifestError, PluginApiError
from orbis.core.models.enums import TestType, Trust
from orbis.plugins import api
from orbis.plugins.manager import PluginRegistry, PluginStatus
from orbis.plugins.manifest import (
    Manifest,
    load_manifest,
    manifest_json_schema,
    validate_manifest_data,
)
from orbis.plugins.trust import TrustStore, files_digest, normalize_dist
from orbis.scope.rules import RuleAction

ROOT = Path(__file__).parents[2]
SCHEMA_FILE = ROOT / "docs" / "schemas" / "plugin-manifest-v1.json"
WHATWEB_MANIFEST = ROOT / "src" / "orbis" / "adapters" / "whatweb" / "manifest.yaml"


# ------------------------------------------------------------------ yardımcılar
def manifest_data(**update: Any) -> dict[str, Any]:
    data = yaml.safe_load(WHATWEB_MANIFEST.read_text())
    data.update(update)
    return data


def adapter_factory(manifest_id: str = "web2", **manifest_update: Any) -> Any:
    """``WhatWebAdapter`` tabanlı harici adaptör fabrikası (çağrı sayısı tutulur)."""

    class Plugin(WhatWebAdapter):
        id = manifest_id

        def __init__(self, **_: object) -> None:
            data = manifest_data(id=manifest_id, **manifest_update)
            super().__init__(manifest=Manifest.model_validate(data))

    def make(**kw: object) -> Plugin:
        make.calls += 1  # type: ignore[attr-defined]
        return Plugin(**kw)

    make.calls = 0  # type: ignore[attr-defined]
    return make


class EP:
    def __init__(
        self, name: str, target: object, dist: str = "orbis-web2", version: str | None = "1.0.0"
    ) -> None:
        self.name = name
        self.value = f"fake:{name}"
        self.dist = SimpleNamespace(name=dist, version=version)
        self._target = target
        self.loaded = False

    def load(self) -> object:
        self.loaded = True
        if isinstance(self._target, BaseException):
            raise self._target
        return self._target


def registry(config: Config, *eps: EP, verified: dict[str, Any] | None = None) -> PluginRegistry:
    return PluginRegistry(
        config=config,
        entry_point_loader=lambda: list(eps),
        trust=TrustStore(config, verified=verified or {}),
    )


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config(tmp_path / "config.toml")


def ack(config: Config, dist: str = "orbis-web2", version: str = "1.0.0") -> None:
    TrustStore(config, verified={}).acknowledge(dist, version)


# ------------------------------------------------------------------ plugin_api
@pytest.mark.parametrize("value", [None, "", "abc", "1.0", "0", "-1", True, 1.5, ["1"]])
def test_invalid_or_missing_plugin_api(value: object) -> None:
    with pytest.raises(PluginApiError) as exc:
        api.check_plugin_api(value, "x")
    assert exc.value.code == "E2005" and exc.value.fix


def test_unsupported_plugin_api_explains_direction() -> None:
    with pytest.raises(PluginApiError) as newer:
        api.check_plugin_api("2", "x")
    assert "orbis'i güncelleyin" in (newer.value.fix or "")
    assert api.check_plugin_api("1") == [] and api.check_plugin_api(1) == []


def test_deprecated_plugin_api_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "DEPRECATED_APIS", {"1": "0.8.0"})
    (warning,) = api.check_plugin_api("1", "x")
    assert "0.8.0" in warning


def test_plugin_api_is_independent_of_platform_version() -> None:
    import orbis

    assert api.PLUGIN_API == "1" and orbis.__version__ != api.PLUGIN_API
    assert orbis.PLUGIN_API == api.PLUGIN_API  # geriye uyumlu dışa aktarım


def test_version_checked_before_schema(tmp_path: Path) -> None:
    """Uyumsuz sürüm, diğer şema hatalarının arasında kaybolmaz: önce E2005."""
    bad = manifest_data(plugin_api="7", unknown_field=1)
    with pytest.raises(PluginApiError):
        validate_manifest_data(bad)
    with pytest.raises(ManifestError) as exc:
        validate_manifest_data(manifest_data(unknown_field=1))
    assert exc.value.code == "E2003"


# ------------------------------------------------------------------ manifest sertleştirme
@pytest.mark.parametrize(
    "exe", ["/usr/bin/nmap", "../nmap", "bin/nmap", "-nmap", ".hidden", "a..b"]
)
def test_executable_must_be_a_name(exe: str) -> None:
    data = manifest_data()
    data["tool"]["executable"] = exe
    with pytest.raises(ManifestError):
        validate_manifest_data(data)


@pytest.mark.parametrize("flag", ["--output", "-oX", "-iL", "--input-file", "-list"])
def test_profiles_cannot_set_io_files(flag: str) -> None:
    data = manifest_data()
    data["profiles"]["standard"]["args"] = [flag, "x"]
    with pytest.raises(ManifestError):
        validate_manifest_data(data)


def test_builtin_manifests_valid_against_published_schema() -> None:
    expected = json.dumps(manifest_json_schema(), indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("ORBIS_UPDATE_GOLDEN") == "1":
        SCHEMA_FILE.write_text(expected, encoding="utf-8")
    assert SCHEMA_FILE.read_text(encoding="utf-8") == expected, (
        "docs/schemas/plugin-manifest-v1.json modelle uyumsuz: ORBIS_UPDATE_GOLDEN=1 ile üretin"
    )
    schema = json.loads(expected)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for path in sorted((ROOT / "src" / "orbis" / "adapters").glob("*/manifest.yaml")):
        validator.validate(yaml.safe_load(path.read_text()))
    assert not validator.is_valid(manifest_data(requires_rot_for=[]))  # extra="forbid"


@settings(max_examples=200, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.recursive(
        st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=20),
        lambda inner: (
            st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=12), inner, max_size=6)
        ),
        max_leaves=30,
    )
)
def test_random_manifests_never_crash_validation(data: object) -> None:
    with contextlib.suppress(ManifestError, PluginApiError):  # başka bir istisna = hata
        validate_manifest_data(data, "rastgele")


@settings(max_examples=150)
@given(
    key=st.sampled_from(
        ["id", "tool", "profiles", "output", "plugin_api", "risk", "execution", "consumes"]
    ),
    value=st.none() | st.integers() | st.text(max_size=30) | st.lists(st.text(max_size=5)),
)
def test_mutated_manifest_fields_return_validation_errors(key: str, value: object) -> None:
    data = manifest_data()
    data[key] = value
    with contextlib.suppress(ManifestError, PluginApiError):
        validate_manifest_data(data)


# ------------------------------------------------------------------ güven ve onay
def test_unacknowledged_plugin_code_is_never_imported(config: Config) -> None:
    make = adapter_factory()
    ep = EP("web2", make)
    reg = registry(config, ep)
    assert not ep.loaded and make.calls == 0
    (pending,) = reg.pending
    assert pending.status is PluginStatus.PENDING and pending.trust is Trust.COMMUNITY
    assert pending.fix == "orbis plugin install orbis-web2"
    assert "web2" not in reg.adapters


def test_acknowledged_community_plugin_loads_with_warning(config: Config) -> None:
    ack(config)
    reg = registry(config, EP("web2", adapter_factory()))
    info = reg.plugins["web2"]
    assert info.trust is Trust.COMMUNITY and info.ok and info.plugin_api == "1"
    assert any("üçüncü taraf" in w for w in info.warnings)


@pytest.mark.parametrize("declared", ["core", "verified"])
def test_manifest_cannot_declare_its_own_trust(config: Config, declared: str) -> None:
    ack(config)
    reg = registry(config, EP("web2", adapter_factory(trust=declared)))
    info = reg.plugins["web2"]
    assert info.trust is Trust.COMMUNITY
    assert any(f"trust: {declared}" in w for w in info.warnings)


class FakeDistribution(Distribution):
    """Diskteki küçük bir dağıtım (RECORD + dosyalar): ADR-012 dosya özeti için."""

    def __init__(self, root: Path, files: dict[str, str], version: str = "1.0.0") -> None:
        self.root = root
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        self.record = "".join(f"{rel},,\n" for rel in files)
        self._version = version

    def read_text(self, filename: str) -> str | None:
        if filename == "RECORD":
            return self.record
        if filename == "METADATA":
            return f"Name: orbis-web2\nVersion: {self._version}\n"
        return None

    def locate_file(self, path: str | os.PathLike[str]) -> Path:
        return self.root / str(path)


def verified_ep(dist: FakeDistribution, version: str = "1.0.0") -> EP:
    ep = EP("web2", adapter_factory(), version=version)
    ep.dist = dist  # type: ignore[assignment]
    return ep


def test_verified_needs_matching_file_digest_and_still_needs_acknowledgement(
    config: Config, tmp_path: Path
) -> None:
    files = {"orbis_web2/__init__.py": "", "orbis_web2/manifest.yaml": "id: web2\n"}
    dist = FakeDistribution(tmp_path / "site", files)
    digest = files_digest(dist)
    assert digest and len(digest) == 64
    verified = {"orbis-web2": {"versions": {"1.0.0": {"files_sha256": digest}}}}
    reg = registry(config, verified_ep(dist), verified=verified)
    assert reg.pending[0].trust is Trust.VERIFIED  # tek onay gerekir
    ack(config)
    reg = registry(config, verified_ep(dist), verified=verified)
    assert reg.plugins["web2"].trust is Trust.VERIFIED
    # Kayıtta olmayan sürüm verified değildir
    ack(config, version="1.1.0")
    other = FakeDistribution(tmp_path / "site2", files, version="1.1.0")
    reg = registry(config, verified_ep(other, "1.1.0"), verified=verified)
    assert reg.plugins["web2"].trust is Trust.COMMUNITY


def test_modified_verified_install_is_community_and_needs_new_approval(
    config: Config, tmp_path: Path
) -> None:
    """ADR-012 kabulü: kurulumdan sonra değiştirilmiş verified paket community olur; eski onay
    yetmez, onay dosya özetine bağlanarak yeniden istenir."""
    files = {"orbis_web2/__init__.py": "", "orbis_web2/adapter.py": "X = 1\n"}
    dist = FakeDistribution(tmp_path / "site", files)
    verified = {"orbis-web2": {"versions": {"1.0.0": {"files_sha256": files_digest(dist)}}}}
    ack(config)
    assert registry(config, verified_ep(dist), verified=verified).plugins["web2"].ok
    (tmp_path / "site/orbis_web2/adapter.py").write_text("X = 2  # değiştirildi\n")
    reg = registry(config, verified_ep(dist), verified=verified)
    (pending,) = reg.pending
    assert pending.trust is Trust.COMMUNITY and "uyuşmuyor" in (pending.error or "")
    check = TrustStore(config, verified=verified).verify("orbis-web2", "1.0.0", dist)
    assert check.status == "mismatch" and check.ack_token
    TrustStore(config, verified={}).acknowledge("orbis-web2", "1.0.0", check.ack_token)
    reg = registry(config, verified_ep(dist), verified=verified)
    info = reg.plugins["web2"]
    assert info.trust is Trust.COMMUNITY and any("uyuşmuyor" in w for w in info.warnings)


def test_registry_entry_without_digest_is_not_verified(config: Config, tmp_path: Path) -> None:
    dist = FakeDistribution(tmp_path / "site", {"orbis_web2/__init__.py": ""})
    for verified in (
        {"orbis-web2": {"versions": ["1.0.0"]}},  # eski liste biçimi
        {"orbis-web2": {"versions": {"1.0.0": {"wheel_sha256": "ab" * 32}}}},
    ):
        reg = registry(config, verified_ep(dist), verified=verified)
        assert reg.pending[0].trust is Trust.COMMUNITY


def test_new_package_version_requires_acknowledgement_again(config: Config) -> None:
    ack(config, version="1.0.0")
    reg = registry(config, EP("web2", adapter_factory(), version="1.1.0"))
    (pending,) = reg.pending
    assert "1.0.0 → 1.1.0" in (pending.error or "")


def test_revoke(config: Config) -> None:
    store = TrustStore(config, verified={})
    store.acknowledge("Orbis_Web2", "1.0.0")
    assert store.is_acknowledged("orbis-web2", "1.0.0")
    assert store.revoke("orbis.web2") and not store.revoke("orbis-web2")
    assert normalize_dist("Orbis_Web2.Plugin") == "orbis-web2-plugin"


# ------------------------------------------------------------------ yalıtılmış hatalar
@pytest.mark.parametrize(
    ("target", "code"),
    [
        (ImportError("modül yok"), "E2007"),
        (SystemExit(3), "E2007"),
        (RuntimeError("plugin içi hata"), "E2007"),
        (lambda **kw: object(), "E2007"),  # manifest yok
        (adapter_factory(plugin_api="2"), "E2005"),
        (adapter_factory(manifest_id="whatweb"), "E2006"),  # çekirdek kimliği
    ],
)
def test_broken_plugin_is_isolated_and_coded(config: Config, target: object, code: str) -> None:
    ack(config)
    ack(config, dist="orbis-good")
    good = EP("good", adapter_factory("good"), dist="orbis-good")
    reg = registry(config, EP("bad", target), good)
    (rejected,) = reg.rejected
    assert rejected.error_code == code and rejected.status is PluginStatus.REJECTED
    assert reg.plugins["good"].ok  # diğer plugin etkilenmedi
    assert {"nmap", "whatweb", "ffuf", "httpx", "gobuster", "dnsx"} <= set(reg.adapters)
    assert reg.plugins["whatweb"].trust is Trust.CORE  # çekirdek ezilmedi


def test_factory_raising_inside_construction_is_isolated(config: Config) -> None:
    ack(config)

    def boom(**_: object) -> None:
        raise SystemExit("plugin sys.exit çağırdı")

    reg = registry(config, EP("web2", boom))
    assert reg.rejected[0].error_code == "E2007"


def test_keyboard_interrupt_is_not_swallowed(config: Config) -> None:
    ack(config)
    with pytest.raises(KeyboardInterrupt):
        registry(config, EP("web2", KeyboardInterrupt()))


def test_duplicate_external_ids_conflict_names_both(config: Config) -> None:
    ack(config, dist="orbis-a")
    ack(config, dist="orbis-b")
    reg = registry(
        config,
        EP("a", adapter_factory("dup"), dist="orbis-a"),
        EP("b", adapter_factory("dup"), dist="orbis-b"),
    )
    assert reg.plugins["dup"].dist == "orbis-a"
    (rejected,) = reg.rejected
    assert rejected.error_code == "E2006"
    assert "orbis-a" in (rejected.error or "") and "orbis-b" in (rejected.error or "")


def test_broken_discovery_does_not_stop_platform(config: Config) -> None:
    def explode() -> list[EP]:
        raise ValueError("bozuk dist-info")

    reg = PluginRegistry(config=config, entry_point_loader=explode)
    assert "nmap" in reg.adapters


# ------------------------------------------------------------------ local (plugin dev)
def write_plugin_package(root: Path, module: str, plugin_id: str, *, plugin_api: str = "1") -> Path:
    """Gerçek bir plugin paketi düzeni: src/<modül>/__init__.py + manifest.yaml."""
    pkg = root / "src" / module
    pkg.mkdir(parents=True)
    (pkg / "manifest.yaml").write_text(
        yaml.safe_dump(manifest_data(id=plugin_id, plugin_api=plugin_api), allow_unicode=True)
    )
    (pkg / "__init__.py").write_text(
        "from pathlib import Path\n"
        "from orbis.adapters.whatweb.adapter import WhatWebAdapter\n"
        "from orbis.plugins.manifest import load_manifest\n\n"
        "class Plugin(WhatWebAdapter):\n"
        f"    id = {plugin_id!r}\n\n"
        "    def __init__(self, **kw):\n"
        "        super().__init__(manifest=load_manifest(Path(__file__).with_name('manifest.yaml')))\n\n"
        "def make(**kw):\n"
        "    return Plugin(**kw)\n"
    )
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "{module.replace("_", "-")}"\nversion = "0.1.0"\n\n'
        f'[project.entry-points."orbis.plugins"]\n{plugin_id} = "{module}:make"\n'
    )
    return root


def test_local_plugin_only_via_dev_mode(config: Config, tmp_path: Path) -> None:
    root = write_plugin_package(tmp_path / "myplugin", "orbis_local_demo", "localweb")
    assert "localweb" not in registry(config).adapters  # dev modu olmadan yüklenmez
    TrustStore(config, verified={}).add_dev(root)
    info = registry(config).plugins["localweb"]
    assert info.trust is Trust.LOCAL and any("orbis plugin dev" in w for w in info.warnings)
    sys.modules.pop("orbis_local_demo", None)


# ------------------------------------------------------------------ T5 / T12
@pytest.fixture
def no_process_no_network(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def deny(name: str) -> Any:
        def _deny(*a: object, **k: object) -> Any:
            calls.append(name)
            raise AssertionError(f"plugin yüklemesi sırasında {name} çağrıldı")

        return _deny

    monkeypatch.setattr(subprocess, "Popen", deny("subprocess.Popen"))
    monkeypatch.setattr(os, "system", deny("os.system"))
    monkeypatch.setattr(os, "fork", deny("os.fork"))
    monkeypatch.setattr(os, "posix_spawn", deny("os.posix_spawn"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", deny("create_subprocess_exec"))
    monkeypatch.setattr(socket.socket, "connect", deny("socket.connect"))
    monkeypatch.setattr(socket, "create_connection", deny("socket.create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", deny("socket.getaddrinfo"))
    return calls


def test_t5_t12_loading_starts_no_process_and_no_network(
    config: Config, tmp_path: Path, no_process_no_network: list[str]
) -> None:
    from orbis.cli.commands.plugin import validate_path

    ack(config)
    root = write_plugin_package(tmp_path / "p", "orbis_t5_demo", "t5web")
    TrustStore(config, verified={}).add_dev(root)
    reg = registry(config, EP("web2", adapter_factory()))
    assert {"web2", "t5web"} <= set(reg.adapters)
    assert all(r.ok for r in validate_path(root))
    assert no_process_no_network == []
    sys.modules.pop("orbis_t5_demo", None)


# ------------------------------------------------------------------ uçtan uca: kurulu paket
DIST = "orbis-demo-plugin"


@pytest.fixture
def installed_plugin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """pip/uv ile kurulmuş bir paketin site-packages'taki hâli."""
    site = tmp_path / "site"
    write_plugin_package(tmp_path / "pkgsrc", "orbis_demo_plugin", "demoweb")
    (site).mkdir()
    pkg_src = tmp_path / "pkgsrc" / "src" / "orbis_demo_plugin"
    (site / "orbis_demo_plugin").mkdir()
    for f in pkg_src.iterdir():
        (site / "orbis_demo_plugin" / f.name).write_bytes(f.read_bytes())
    info = site / "orbis_demo_plugin-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: orbis-demo-plugin\nVersion: 0.1.0\n"
        "Summary: Demo orbis plugin\nAuthor: Test Yazar\n"
    )
    (info / "entry_points.txt").write_text("[orbis.plugins]\ndemoweb = orbis_demo_plugin:make\n")
    monkeypatch.syspath_prepend(str(site))
    yield site
    sys.modules.pop("orbis_demo_plugin", None)


def test_end_to_end_installed_package(
    isolated_home: Path, installed_plugin: Path, fake_web_tools: Path
) -> None:
    runner = CliRunner()
    STATE._app = None
    STATE.workspace = None

    def run(*args: str, input: str | None = None):  # type: ignore[no-untyped-def]
        return runner.invoke(cli, list(args), catch_exceptions=False, input=input)

    try:
        run("init", "lab", "--accept-terms")
        listed = json.loads(run("--json", "plugin", "list", "--no-health").output)
        demo = next(p for p in listed if p["id"] == "demoweb")
        assert demo["status"] == "pending" and demo["dist"] == DIST

        r = run("plugin", "install", DIST, input="n\n")  # reddedildi → onay yok
        assert r.exit_code == 4 and "üçüncü taraf" in r.output
        r = run("plugin", "install", DIST, "--yes")
        assert r.exit_code == 0, r.output
        assert "yüklendi" in r.output

        STATE._app = None
        listed = json.loads(run("--json", "plugin", "list", "--no-health").output)
        demo = next(p for p in listed if p["id"] == "demoweb")
        assert demo["status"] == "loaded" and demo["trust"] == "community"
        assert demo["plugin_api"] == "1"

        # Onaylanan plugin, çekirdekteki herhangi bir adaptör gibi tarama yapar
        app = Application()
        app.scope.add_rule(
            app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
        )
        prepared = asyncio.run(
            app.scans.prepare("demoweb", ScanRequest(targets=("http://192.0.2.10:18080/",)))
        )
        outcome = asyncio.run(app.scans.execute(prepared, approved_via="--yes"))
        assert outcome.state.value == "COMPLETED"
        app.close()

        r = run("plugin", "revoke", DIST)
        assert r.exit_code == 0
        STATE._app = None
        listed = json.loads(run("--json", "plugin", "list", "--no-health").output)
        assert next(p for p in listed if p["id"] == "demoweb")["status"] == "pending"
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None


def test_install_never_downloads(isolated_home: Path) -> None:
    runner = CliRunner()
    STATE._app = None
    r = runner.invoke(cli, ["plugin", "install", "orbis-yok-boyle-paket"])
    assert r.exit_code != 0
    assert r.exception is not None and getattr(r.exception, "code", "") == "E2008"
    STATE._app = None


def test_cli_validate_and_dev(isolated_home: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    STATE._app = None
    good = write_plugin_package(tmp_path / "good", "orbis_cli_good", "cligood")
    bad = write_plugin_package(tmp_path / "bad", "orbis_cli_bad", "clibad", plugin_api="9")
    try:
        r = runner.invoke(cli, ["plugin", "validate", str(good)])
        assert r.exit_code == 0 and "cligood" in r.output
        r = runner.invoke(cli, ["--json", "plugin", "validate", str(bad)])
        data = json.loads(r.output)
        assert r.exit_code == 1 and not data["ok"]
        assert any(x["code"] == "E2005" for x in data["results"])
        r = runner.invoke(cli, ["plugin", "dev", str(bad)])
        assert r.exit_code == 1  # geçersiz plugin geliştirici moduna alınmaz
        r = runner.invoke(cli, ["plugin", "dev", str(good)])
        assert r.exit_code == 0 and "local" in r.output
        r = runner.invoke(cli, ["plugin", "dev", str(good), "--off"])
        assert r.exit_code == 0
        assert TrustStore(Config(), verified={}).dev_paths() == {}
    finally:
        sys.modules.pop("orbis_cli_good", None)
        STATE._app = None


def test_manifest_file_loader_still_works() -> None:
    assert load_manifest(WHATWEB_MANIFEST).id == "whatweb"


def test_verified_entry_script_matches_load_time_digest(config: Config, tmp_path: Path) -> None:
    """Bakımcı aracının yazdığı özet, yüklemede hesaplananla aynı: kayıt girdisi doğrudan
    kullanılabilir."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "verified_entry", Path(__file__).parents[2] / "scripts" / "verified_entry.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dist = FakeDistribution(tmp_path / "site", {"orbis_web2/__init__.py": "A = 1\n"})
    wheel = tmp_path / "w.whl"
    wheel.write_bytes(b"wheel")
    out = mod.entry(dist, wheel, "github.com/x/y/.github/workflows/release.yml")
    item = out["orbis-web2"]["versions"]["1.0.0"]
    assert item["files_sha256"] == files_digest(dist)
    assert item["wheel_sha256"] == hashlib.sha256(b"wheel").hexdigest()
    reg = registry(config, verified_ep(dist), verified=out)
    assert reg.pending[0].trust is Trust.VERIFIED


# ------------------------------------------------------------------ izin beyanı (ADR-011)
SDKWEB_MANIFEST = (
    Path(__file__).parents[1]
    / "fixtures/plugins/orbis-sdk-whatweb/src/orbis_sdk_whatweb/manifest.yaml"
).read_text()


def _with_permissions(block: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(SDKWEB_MANIFEST)
    data["permissions"] = yaml.safe_load(block)
    return data


def test_permissions_are_optional_and_validated() -> None:
    assert validate_manifest_data(yaml.safe_load(SDKWEB_MANIFEST), "m")[0].permissions is None
    ok = validate_manifest_data(
        _with_permissions("{network: ['api.example.com:443'], env: [SDKWEB_TOKEN]}"), "m"
    )[0]
    assert ok.permissions is not None and ok.permissions.network == ["api.example.com:443"]
    assert ok.permissions.subprocess is False and ok.permissions.read == []
    for bad in ("{network: anywhere}", "{env: ['lower']}", "{network: ['host']}", "{exec: true}"):
        with pytest.raises(ManifestError):
            validate_manifest_data(_with_permissions(bad), "m")


def test_install_panel_shows_declared_permissions_without_importing(tmp_path: Path) -> None:
    from orbis.cli.commands.plugin import _permission_lines

    text = yaml.safe_dump(
        _with_permissions("{network: none, env: [SDKWEB_TOKEN], subprocess: true}")
    )
    dist = FakeDistribution(
        tmp_path / "site",
        {"orbis_web2/manifest.yaml": text, "orbis_web2/__init__.py": "raise SystemExit(9)\n"},
    )
    lines = " ".join(t.plain for t in _permission_lines(dist))
    assert "bildirimsel" in lines and "SDKWEB_TOKEN" in lines and "ağ: none" in lines
    assert "alt süreç: evet" in lines


def test_declared_env_is_allowed_but_dangerous_names_never(tmp_path: Path) -> None:
    from orbis.core.plugin_guard import SpecContext, spec_problems

    manifest = Manifest.model_validate(
        _with_permissions("{env: [EXTRA_TOKEN, LD_PRELOAD]}") | {"trust": "community"}
    )
    adapter = WhatWebAdapter(manifest=manifest)
    req = ScanRequest(targets=("http://192.0.2.10/",))
    spec = adapter.build(req, tmp_path)
    ctx = SpecContext.build(req, tmp_path, manifest)
    import dataclasses

    assert spec_problems(dataclasses.replace(spec, env_overrides={"EXTRA_TOKEN": "x"}), ctx) == []
    out = spec_problems(dataclasses.replace(spec, env_overrides={"LD_PRELOAD": "/x.so"}), ctx)
    assert any("LD_PRELOAD" in p for p in out)
