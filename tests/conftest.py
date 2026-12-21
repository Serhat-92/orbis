from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

# Testler kaynak dilde (Türkçe) çalışır; İngilizce testleri dili kendisi seçer (set_language).
os.environ["ORBIS_LANG"] = "tr"

# TUI testleri animasyonsuz çalışır. Sekme alt çizgisi gibi animasyonlar zamanlayıcıya bağlıdır ve
# CI'da iki kez tamamlanmadı: yerelde 970 s, CI'da 30 s (settle: "animasyon bitmedi: çalışan=
# [highlight_start, highlight_end]"). Kök neden Textual'ın animatör zamanlayıcısında, bulunamadı.
# Animasyonsuz modda alt çizgi doğrudan son konumuna gider; ekran görüntüleri aynıdır.
# Textual sabiti içe aktarımda okur; içe aktarım sırasından bağımsız olsun diye sabit de ayarlanır.
os.environ["TEXTUAL_ANIMATIONS"] = "none"
import textual.constants as _textual_constants

_textual_constants.TEXTUAL_ANIMATIONS = "none"

from orbis.core.application import Application  # noqa: E402 — ortam önce ayarlanır

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
FAKE_TOOLS = TESTS / "fake_tools"
GOLDEN = TESTS / "golden"


def fake_tool(name: str) -> str:
    return str(FAKE_TOOLS / name)


def static_resolver(table: dict[str, Sequence[str]]):  # type: ignore[no-untyped-def]
    def resolve(name: str) -> Sequence[str]:
        return tuple(table.get(name, ()))

    return resolve


@pytest.fixture
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ORBIS_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("ORBIS_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path


@pytest.fixture
def fake_nmap_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """PATH başına 'nmap' adında sahte bir araç koyar."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "nmap").symlink_to(FAKE_TOOLS / "fake_nmap")
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")
    return bindir


def go_buildinfo(module: str, version: str) -> bytes:
    """Go yapı bilgisi taklidi (orbis.execution.offline'ın okuduğu biçim). Kabukta çalışmaz:
    ``: <<'GOBUILDINFO'`` bloğunun içindedir."""
    return (
        b": <<'GOBUILDINFO'\n\xff Go buildinf:\n"
        + f"mod\t{module}\tv{version}\th1:fake\n".encode()
        + b"GOBUILDINFO\n"
    )


def go_fake(bindir: Path, name: str, module: str, version: str) -> Path:
    """Go aracı gibi görünen sahte araç: yapı bilgisi + ``fake_web_tool``'u bu adla çağırır."""
    path = bindir / name
    path.write_bytes(
        b"#!/bin/sh\n"
        + go_buildinfo(module, version)
        + f'FAKE_TOOL_NAME={name} FAKE_TOOL_BINDIR="{bindir}" '
        f'exec python3 "{FAKE_TOOLS / "fake_web_tool"}" "$@"\n'.encode()
    )
    path.chmod(0o755)
    return path


@pytest.fixture
def fake_web_tools(fake_nmap_path: Path) -> Path:
    """PATH'e sahte ffuf/whatweb/httpx/gobuster ekler (nmap de sahte)."""
    for name in ("ffuf", "whatweb", "gobuster"):
        (fake_nmap_path / name).symlink_to(FAKE_TOOLS / "fake_web_tool")
    # httpx ProjectDiscovery Go aracı: sürümü ikiliden okunur (çalıştırılmaz); sahte araç Go yapı
    # bilgisi taşıyan bir sarmalayıcıdır.
    go_fake(fake_nmap_path, "httpx", "github.com/projectdiscovery/httpx", "1.6.9")
    # Web akışı gerçek lab çıktılarıyla tutarlı olsun: nmap de lab çıktısını döndürür.
    (fake_nmap_path / "nmap-fixture").write_text("nmap/7.993/lab_services.xml")
    return fake_nmap_path


@pytest.fixture
def wordlist(tmp_path: Path) -> Path:
    wl = tmp_path / "words.txt"
    wl.write_text("admin\nbackup\nindex.php\n")
    return wl


@pytest.fixture
def app(isolated_home: Path) -> Iterator[Application]:
    a = Application(resolver=static_resolver({"app.example.com": ["192.0.2.10"]}))
    a.workspaces.init("lab")
    yield a
    a.close()


# Güçlü onay (MÜDAHALECİ) akışı testleri için: çekirdekte INTRUSIVE üreten gerçek bir ham argüman
# yolu kalmadı (NSE ham argümanda yasak, nmap/nse.py). Test adaptörü, nmap'in zararsız bir
# seçeneğine (--version-all) MÜDAHALECİ risk verir; akışın kendisi (onay, --yes reddi, yazılı
# güçlü onay) değişmeden sınanır.
INTRUSIVE_TEST_FLAG = "--version-all"


def intrusive_nmap_adapter():  # type: ignore[no-untyped-def]
    from orbis.adapters.nmap.adapter import NmapAdapter
    from orbis.core.models.enums import Risk

    m = NmapAdapter().manifest
    overrides = {**m.param_risk_overrides, INTRUSIVE_TEST_FLAG: Risk.INTRUSIVE}
    return NmapAdapter(manifest=m.model_copy(update={"param_risk_overrides": overrides}))


def use_intrusive_nmap(app: Application) -> None:
    """ScanService'in kendi adaptör eşlemesinde nmap'i test adaptörüyle değiştirir
    (``app.plugins.adapters`` her çağrıda yeni bir sözlük döndürür)."""
    adapters = dict(app.scans.adapters)
    adapters["nmap"] = intrusive_nmap_adapter()
    app.scans.adapters = adapters
