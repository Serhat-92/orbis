from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from aracim.adapters.whatweb.adapter import WhatWebAdapter
from aracim.core import config as cfgmod
from aracim.core.config import Config
from aracim.core.exceptions import ConfigError, InputError
from aracim.core.models.enums import Trust
from aracim.execution.validation import validate_wordlist
from aracim.plugins.health import Health, check_tool
from aracim.plugins.manager import PluginRegistry
from aracim.plugins.manifest import load_manifest

# ------------------------------------------------------------------ config


def test_config_roundtrip_and_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = Config(tmp_path / "config.toml")
    c.set("wordlists.web.standard", '/x/"quoted" words.txt')
    c.set("tools.httpx.executable", "httpx-toolkit")
    assert c.get("wordlists.web.standard") == '/x/"quoted" words.txt'
    assert Config(tmp_path / "config.toml").items()["tools.httpx.executable"] == "httpx-toolkit"
    monkeypatch.setenv("ARACIM_TOOLS_HTTPX_EXECUTABLE", "pd-httpx")
    assert c.get("tools.httpx.executable") == "pd-httpx"
    assert c.executable("httpx", "httpx") == "pd-httpx"


@pytest.mark.parametrize(
    "key", ["foo", "evil.key", "tools.subfinder.api_key", "wordlists.web.token"]
)
def test_config_rejects_bad_or_secret_keys(tmp_path: Path, key: str) -> None:
    with pytest.raises(ConfigError):
        Config(tmp_path / "c.toml").set(key, "v")


def test_config_rejects_newlines(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        Config(tmp_path / "c.toml").set("ui.mode", "a\nb = 1")


def test_wordlist_detection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seclists = tmp_path / "seclists"
    target = seclists / cfgmod.WORDLIST_CANDIDATES["standard"]
    target.parent.mkdir(parents=True)
    target.write_text("a\n")
    monkeypatch.setattr(cfgmod, "SECLISTS_DIRS", (tmp_path / "nope", seclists))
    c = Config(tmp_path / "c.toml")
    assert c.wordlist("standard") == target
    c.set("wordlists.web.standard", "/custom.txt")
    assert c.wordlist("standard") == Path("/custom.txt")


def test_validate_wordlist(tmp_path: Path) -> None:
    f = tmp_path / "w.txt"
    f.write_text("a")
    assert validate_wordlist(str(f)) == str(f.resolve())
    for bad in (str(tmp_path / "missing.txt"), str(tmp_path), "/dev/null", "/proc/self/environ"):
        with pytest.raises(InputError):
            validate_wordlist(bad)


# ------------------------------------------------------------------ registry


class _EP:
    def __init__(self, name: str, factory: object) -> None:
        self.name = name
        self.value = f"fake:{name}"
        self.dist = SimpleNamespace(name=f"aracim-{name}")
        self._factory = factory

    def load(self) -> object:
        if isinstance(self._factory, Exception):
            raise self._factory
        return self._factory


class _Community(WhatWebAdapter):
    id = "whatweb2"

    def __init__(self, **kw: object) -> None:
        manifest = load_manifest(WhatWebAdapter.manifest_file).model_copy(update={"id": "whatweb2"})
        super().__init__(manifest=manifest)


def test_registry_builtins_and_entry_points(tmp_path: Path) -> None:
    eps = [
        _EP("good", _Community),
        _EP("broken", ImportError("modül yok")),
        _EP("dupe", lambda **kw: WhatWebAdapter()),
        _EP("notadapter", lambda **kw: object()),
    ]
    reg = PluginRegistry(config=Config(tmp_path / "c.toml"), entry_point_loader=lambda: eps)
    assert {"nmap", "ffuf", "whatweb", "httpx", "gobuster", "whatweb2"} <= set(reg.adapters)
    good = reg.plugins["whatweb2"]
    assert good.trust is Trust.COMMUNITY  # harici plugin 'core' ilan edemez
    assert any("core" in w for w in good.warnings)
    rejected = {p.id: p.error for p in reg.rejected}
    assert set(rejected) == {"broken", "dupe", "notadapter"}
    assert "zaten kayıtlı" in (rejected["dupe"] or "")


def test_registry_executable_override(tmp_path: Path) -> None:
    c = Config(tmp_path / "c.toml")
    c.set("tools.httpx.executable", "httpx-toolkit")
    reg = PluginRegistry(config=c, entry_point_loader=lambda: [])
    assert reg.adapters["httpx"].executable == "httpx-toolkit"  # type: ignore[attr-defined]


# ------------------------------------------------------------------ doctor


async def test_doctor_statuses(fake_web_tools: Path, tmp_path: Path) -> None:
    c = Config(tmp_path / "c.toml")
    wl = tmp_path / "w.txt"
    wl.write_text("a")
    for p in ("fast", "standard", "deep"):
        c.set(f"wordlists.web.{p}", str(wl))
    ffuf = load_manifest(Path(__file__).parents[2] / "src/aracim/adapters/ffuf/manifest.yaml")
    ok = await check_tool(ffuf, config=c)
    assert ok.status is Health.OK and ok.version == "2.1.0" and ok.usable

    (fake_web_tools / "version-ffuf").write_text("1.5.0")
    old = await check_tool(ffuf, config=c)
    assert old.status is Health.WARN and "desteklenmeyen" in old.message

    missing_wl = await check_tool(ffuf, config=Config(tmp_path / "empty.toml"))
    assert any("Wordlist" in n for n in missing_wl.notes) or missing_wl.status is Health.WARN

    gob = load_manifest(Path(__file__).parents[2] / "src/aracim/adapters/gobuster/manifest.yaml")
    g = await check_tool(gob, config=c)
    assert g.status is Health.WARN and any("text-fallback" in n for n in g.notes)

    miss = await check_tool(ffuf, executable="definitely-not-ffuf", config=c)
    assert miss.status is Health.MISS and not miss.usable


async def test_doctor_detects_wrong_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Python 'httpx' CLI'ı ProjectDiscovery httpx sanılmamalı."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "httpx"
    fake.write_text(
        "#!/usr/bin/env python3\nprint('The httpx command line client could not run because "
        "the required dependencies were not installed.')\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:/usr/bin:/bin")
    m = load_manifest(Path(__file__).parents[2] / "src/aracim/adapters/httpx/manifest.yaml")
    r = await check_tool(m)
    assert r.status is Health.FAIL and not r.usable
    assert any("ProjectDiscovery" in n for n in r.notes)
    assert any("could not run" in n for n in r.notes)  # gerçek hata görünür
