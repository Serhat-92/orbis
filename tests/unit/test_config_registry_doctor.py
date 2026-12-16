from __future__ import annotations

from pathlib import Path

import pytest

from orbis.core import config as cfgmod
from orbis.core.config import Config
from orbis.core.exceptions import ConfigError, InputError
from orbis.execution.validation import validate_wordlist
from orbis.plugins.health import Health, check_tool
from orbis.plugins.manager import PluginRegistry
from orbis.plugins.manifest import load_manifest

# ------------------------------------------------------------------ config


def test_config_roundtrip_and_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = Config(tmp_path / "config.toml")
    c.set("wordlists.web.standard", '/x/"quoted" words.txt')
    c.set("tools.httpx.executable", "httpx-toolkit")
    assert c.get("wordlists.web.standard") == '/x/"quoted" words.txt'
    assert Config(tmp_path / "config.toml").items()["tools.httpx.executable"] == "httpx-toolkit"
    monkeypatch.setenv("ORBIS_TOOLS_HTTPX_EXECUTABLE", "pd-httpx")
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
    ffuf = load_manifest(Path(__file__).parents[2] / "src/orbis/adapters/ffuf/manifest.yaml")
    ok = await check_tool(ffuf, config=c)
    assert ok.status is Health.OK and ok.version == "2.1.0" and ok.usable

    (fake_web_tools / "version-ffuf").write_text("1.5.0")
    old = await check_tool(ffuf, config=c)
    assert old.status is Health.WARN and "desteklenmeyen" in old.message

    missing_wl = await check_tool(ffuf, config=Config(tmp_path / "empty.toml"))
    assert any("Wordlist" in n for n in missing_wl.notes) or missing_wl.status is Health.WARN

    gob = load_manifest(Path(__file__).parents[2] / "src/orbis/adapters/gobuster/manifest.yaml")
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
    m = load_manifest(Path(__file__).parents[2] / "src/orbis/adapters/httpx/manifest.yaml")
    marker = tmp_path / "ran"
    fake.write_text(fake.read_text() + f"open({str(marker)!r}, 'w').close()\n")
    r = await check_tool(m)
    assert r.status is Health.FAIL and not r.usable
    # ProjectDiscovery httpx sürüm sorgusunda ağa çıktığı için sürüm yalnızca ikiliden okunur:
    # Python betiği Go ikilisi değil → farklı program; betik hiç çalıştırılmaz.
    assert any("Go ikilisi değil" in n and "projectdiscovery/httpx" in n for n in r.notes)
    assert not marker.exists()
