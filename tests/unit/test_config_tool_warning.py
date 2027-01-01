"""``config set tools.<araç>.executable``: işe yaramayacak değerde uyarı (K-02). Ayar yazılır,
çıkış kodu 0 kalır, uyarı stderr'e gider."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.exceptions import ConfigError


@pytest.fixture
def config_set(app: Application, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(STATE, "_app", app)
    monkeypatch.setenv("COLUMNS", "300")

    def run(key: str, value: str) -> Result:
        r = CliRunner().invoke(cli, ["config", "set", key, value])
        assert r.exit_code == 0, r.output
        assert app.config.get(key) == value  # her durumda yazılır
        assert f"✔ {key} = {value}" in r.stdout and "⚠" not in r.stdout
        return r

    return run


def test_existing_tool_has_no_warning(config_set, fake_nmap_path: Path) -> None:  # type: ignore[no-untyped-def]
    assert config_set("tools.nmap.executable", "nmap").stderr == ""  # PATH'te aranır
    assert config_set("tools.nmap.executable", str(fake_nmap_path / "nmap")).stderr == ""
    assert config_set("ui.language", "tr").stderr == ""


def test_unusable_path_warns(config_set, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    plain = tmp_path / "nmap.txt"
    plain.write_text("çalıştırılamaz")
    for value in ("/yok/nmap", "yok-boyle-arac", "~/bin/nmap-yok", str(tmp_path), str(plain)):
        err = config_set("tools.nmap.executable", value).stderr
        assert "⚠" in err and ("bulunamadı" in err or "Göreli" in err), value


def test_relative_path_warns(  # type: ignore[no-untyped-def]
    config_set, fake_nmap_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(fake_nmap_path)  # buradan bulunur, ama tarama başka klasörde başlar
    assert "Göreli yol" in config_set("tools.nmap.executable", "./nmap").stderr


def test_unknown_tool_or_setting_warns(config_set) -> None:  # type: ignore[no-untyped-def]
    err = config_set("tools.nmapp.executable", "/usr/bin/env").stderr
    assert "Bilinmeyen araç: nmapp" in err and "nmap" in err
    assert "tools.nmap.executable" in config_set("tools.nmap.path", "/usr/bin/env").stderr


def test_key_without_setting_warns(config_set) -> None:  # type: ignore[no-untyped-def]
    assert "⚠" in config_set("tools.nmap", "/usr/bin/env").stderr


@pytest.mark.parametrize(
    ("first", "second"),
    [("tools.nmap.executable", "tools.nmap"), ("tools.nmap", "tools.nmap.executable")],
)
def test_clashing_key_does_not_corrupt_config(app: Application, first: str, second: str) -> None:
    """Önceden dosya bozuluyor, sonraki her komut E1009 veriyordu."""
    app.config.set(first, "nmap")
    with pytest.raises(ConfigError) as e:
        app.config.set(second, "nmap")
    assert first in e.value.what
    assert app.config.items() == {first: "nmap"}
