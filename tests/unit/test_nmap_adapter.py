from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import Adapter, ScanRequest
from orbis.adapters.nmap.adapter import NmapAdapter
from orbis.core.exceptions import (
    InputError,
    InvalidProfileError,
    InvalidTargetError,
    ManifestError,
    PluginApiError,
)
from orbis.core.models.enums import Risk, TestType
from orbis.plugins.manifest import (
    Manifest,
    load_manifest,
    validate_manifest_data,
    version_satisfies,
)

WD = Path("/ws/scans/0001")


@pytest.fixture(scope="module")
def nmap() -> NmapAdapter:
    return NmapAdapter()


def test_protocol(nmap: NmapAdapter) -> None:
    assert isinstance(nmap, Adapter)


def test_build_standard(nmap: NmapAdapter) -> None:
    spec = nmap.build(ScanRequest(targets=("10.10.10.5",)), WD)
    assert spec.argv == (
        "nmap",
        "-sV",
        "--top-ports",
        "1000",
        "--max-rate",
        "300",
        "-oX",
        "/ws/scans/0001/raw.xml",
        "--stats-every",
        "10s",
        "--",
        "10.10.10.5",
    )
    assert spec.test_type is TestType.ACTIVE_DISCOVERY
    assert spec.risk is Risk.ACTIVE_LIGHT and not spec.requires_root


def test_build_is_pure_and_deterministic(nmap: NmapAdapter, tmp_path: Path) -> None:
    req = ScanRequest(targets=("10.10.10.5", "App.Example.com"), profile="fast")
    a, b = nmap.build(req, tmp_path), nmap.build(req, tmp_path)
    assert a == b
    assert list(tmp_path.iterdir()) == []  # dosya sistemine dokunmaz
    assert a.targets == ("10.10.10.5", "app.example.com")


def test_deep_profile_risk(nmap: NmapAdapter) -> None:
    assert nmap.build(ScanRequest(targets=("10.0.0.1",), profile="deep"), WD).risk is Risk.ACTIVE


def test_ports_option_replaces_selectors(nmap: NmapAdapter) -> None:
    spec = nmap.build(ScanRequest(targets=("10.0.0.1",), options={"ports": "443,80"}), WD)
    assert "--top-ports" not in spec.argv
    i = spec.argv.index("-p")
    assert spec.argv[i + 1] == "80,443" and spec.ports == "80,443"
    assert {c.domain for c in nmap.coverage(spec)} == {"ports:80,443"}


def test_raw_args_risk_and_root(nmap: NmapAdapter) -> None:
    spec = nmap.build(ScanRequest(targets=("10.0.0.1",), raw_args=("--script", "vuln", "-sS")), WD)
    assert spec.risk is Risk.INTRUSIVE
    assert spec.requires_root


@pytest.mark.parametrize("bad", ["-oN", "-oX/tmp/x", "-iL", "--excludefile", "--resume=x", "-oA"])
def test_raw_args_forbidden(nmap: NmapAdapter, bad: str) -> None:
    with pytest.raises(InputError):
        nmap.build(ScanRequest(targets=("10.0.0.1",), raw_args=(bad, "f")), WD)


def test_unknown_profile(nmap: NmapAdapter) -> None:
    with pytest.raises(InvalidProfileError):
        nmap.build(ScanRequest(targets=("10.0.0.1",), profile="turbo"), WD)
    with pytest.raises(InvalidProfileError):
        nmap.build(ScanRequest(targets=("10.0.0.1",), profile="custom"), WD)


def test_url_target_rejected(nmap: NmapAdapter) -> None:
    with pytest.raises(InvalidTargetError):
        nmap.build(ScanRequest(targets=("http://example.com/",)), WD)


def test_explain_covers_every_token(nmap: NmapAdapter) -> None:
    spec = nmap.build(ScanRequest(targets=("10.0.0.1",), raw_args=("--unknown-flag",)), WD)
    ex = nmap.explain(spec)
    tokens = " ".join(e.token for e in ex).split()
    assert tokens == list(spec.argv[1:])
    unknown = next(e for e in ex if e.token == "--unknown-flag")
    assert unknown.summary == "açıklama yok"
    assert all(e.summary != "açıklama yok" for e in ex if e.token != "--unknown-flag")


def test_manifest_validation(tmp_path: Path) -> None:
    m = load_manifest(Path(__file__).parents[2] / "src/orbis/adapters/nmap/manifest.yaml")
    data = m.model_dump(by_alias=True, mode="json")
    data["requires_rot_for"] = []
    with pytest.raises(ValueError):
        Manifest.model_validate(data)
    data.pop("requires_rot_for")
    data["plugin_api"] = "2"
    with pytest.raises(PluginApiError) as exc:  # sürüm, şemadan önce ve kendi koduyla (E2005)
        validate_manifest_data(data)
    assert exc.value.code == "E2005"
    data["plugin_api"] = "1"
    data["profiles"]["standard"]["args"] = ["-iL", "x"]
    with pytest.raises(ValueError):
        Manifest.model_validate(data)
    bad = tmp_path / "m.yaml"
    bad.write_text("id: [")
    with pytest.raises(ManifestError):
        load_manifest(bad)


@pytest.mark.parametrize(
    ("v", "ok"),
    [("7.95", True), ("7.993", True), ("7.94SVN", True), ("7.80", False), ("8.0", False)],
)
def test_version_satisfies(v: str, ok: bool) -> None:
    assert version_satisfies(v, ">=7.90,<8") is ok


# ------------------------------------------------------------------ yasak bayrak yazım varyantları
# nmap getopt_long_only kullanır: uzun seçenek tek tireyle (-datadir) ve tek anlamlı önekiyle
# (--datad) de kabul edilir. nmap 7.993'te ağsız ad alanında `<varyant> -V` ile denetlendi.
@pytest.mark.parametrize(
    "bad",
    [
        "-datadir",
        "--datad",
        "-stylesheet",
        "--styles",
        "-excludefile",
        "--excludef",
        "-append-output",
        "--append-out",
        "-script-args-file",
        "-servicedb",
        "--versiond",
        "-iflist",
    ],
)
def test_forbidden_long_options_cannot_be_bypassed(nmap: NmapAdapter, bad: str) -> None:
    with pytest.raises(InputError):
        nmap.build(ScanRequest(targets=("192.0.2.10",), raw_args=(bad, "x")), WD)


@pytest.mark.parametrize("ok", ["--exclude", "-v", "-sS", "-Pn", "--max-retries", "-p80", "-T4"])
def test_real_options_that_look_like_prefixes_stay_allowed(nmap: NmapAdapter, ok: str) -> None:
    """--exclude aracın kendi seçeneği (tam ad önekten önce gelir); tek harfli adlar kısa seçenektir."""
    raw = (ok, "192.0.2.11") if ok == "--exclude" else (ok,)
    spec = nmap.build(ScanRequest(targets=("192.0.2.10",), raw_args=raw), WD)
    assert ok in spec.argv
