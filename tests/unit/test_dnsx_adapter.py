"""DNSx adaptörü: argv, wildcard sondası, çözücü doğrulama, zararlı bayraklar, kapsam."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from orbis.adapters.base import Adapter, ScanRequest
from orbis.adapters.common import NO_EXPLANATION
from orbis.adapters.dnsx.adapter import WILDCARD_PROBE_LABEL, DnsxAdapter, wildcard_probes
from orbis.core.exceptions import InputError, InvalidTargetError
from orbis.core.models.enums import TestType
from orbis.execution.validation import validate_resolver
from orbis.plugins.health import Health, check_tool
from orbis.scope.evaluator import ScopeEvaluator
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule
from tests.conftest import static_resolver

WD = Path("/ws/scans/0001")
AD = TestType.ACTIVE_DISCOVERY


def build(*names: str, **options: object):  # type: ignore[no-untyped-def]
    return DnsxAdapter().build(ScanRequest(targets=names, options=options), WD)


def test_protocol_and_manifest() -> None:
    a = DnsxAdapter()
    assert isinstance(a, Adapter)
    assert a.manifest.contacts_target is False
    assert a.manifest.scope_test_type is AD


def test_argv() -> None:
    spec = build("web.lab.example", "Alias.Lab.Example.", resolver="127.0.0.1:15353")
    argv = spec.argv
    assert argv[0] == "dnsx" and argv[1] == "-l"
    names = argv[2].split(",")
    assert names[:2] == ["web.lab.example", "alias.lab.example"]
    assert f"{WILDCARD_PROBE_LABEL}.lab.example" in names
    assert spec.targets == ("web.lab.example", "alias.lab.example")  # sondalar hedef değil
    assert argv[argv.index("-r") + 1] == "127.0.0.1:15353"
    for flag in ("-json", "-resp", "-silent", "-nc", "-duc"):
        assert flag in argv
    # standard: açık tür bayrağı yok (bayrak NXDOMAIN'i gizler; gerçek dnsx 1.3.1 davranışı)
    assert not {"-a", "-aaaa", "-cname"} & set(argv)
    assert argv[argv.index("-rcode") + 1] == "noerror,nxdomain"
    assert argv[-1] == "-duc"  # güncelleme kontrolü GitHub'a bağlanmasın
    assert spec.ports is None
    assert {(c.target, c.check, c.domain) for c in DnsxAdapter().coverage(spec)} == {
        ("web.lab.example", "dns_resolve", "A,CNAME"),
        ("alias.lab.example", "dns_resolve", "A,CNAME"),
    }
    deep = DnsxAdapter().build(ScanRequest(targets=("web.lab.example",), profile="deep"), WD)
    assert {c.domain for c in DnsxAdapter().coverage(deep)} == {"A,AAAA,CNAME,MX,NS"}


def test_wildcard_probes() -> None:
    assert wildcard_probes(["a.wild.lab.example", "b.wild.lab.example", "lab.example"]) == [
        f"{WILDCARD_PROBE_LABEL}.wild.lab.example"
    ]


def test_only_hostnames_accepted() -> None:
    for bad in ("192.0.2.10", "http://web.lab.example/", "192.0.2.0/24", "-trace"):
        with pytest.raises(InvalidTargetError):
            build(bad)


@pytest.mark.parametrize(
    "flag",
    [
        "-l",
        "-r",
        "-o",
        "-up",
        "-update",
        "-auth",
        "-trace",
        "-asn",
        "-axfr",
        "-ot",
        "-resume",
        "-auto-wildcard",
        "-rcode",
        "-proxy",
        "-w",
    ],
)
def test_forbidden_raw_flags(flag: str) -> None:
    with pytest.raises(InputError):
        DnsxAdapter().build(ScanRequest(targets=("web.lab.example",), raw_args=(flag, "x")), WD)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("127.0.0.1:15353", "127.0.0.1:15353"),
        ("192.0.2.53", "192.0.2.53:53"),
        ("[::1]:5353", "[::1]:5353"),
        ("::1", "[::1]:53"),
    ],
)
def test_validate_resolver(value: str, expected: str) -> None:
    assert validate_resolver(value) == expected


@pytest.mark.parametrize(
    "bad", ["ns.example.com", "127.0.0.1:0", "127.0.0.1:99999", "1.2.3:53", "-r", "[::1]x"]
)
def test_validate_resolver_rejects(bad: str) -> None:
    with pytest.raises(InputError):
        validate_resolver(bad)


def test_explain_documents_every_profile_token() -> None:
    a = DnsxAdapter()
    for profile in a.manifest.profiles:
        spec = a.build(
            ScanRequest(
                targets=("web.lab.example",),
                profile=profile,
                options={"resolver": "127.0.0.1:15353"},
            ),
            WD,
        )
        missing = [e.token for e in a.explain(spec) if e.summary == NO_EXPLANATION]
        assert missing == [], (profile, missing)


def test_contacts_target_skips_resolution_and_port_checks_only() -> None:
    """DNS sorgusu çözümlenen IP'ye gitmez: kapsam dışı IP'ye çözümlenen ad DNSx için
    izinli, ağ taraması için reddedilir. Hariç tutma ve ad kuralları yine geçerli."""
    rules = [
        ScopeRule(id="w", action=RuleAction.INCLUDE, kind=RuleKind.WILDCARD, value="*.lab.example"),
        ScopeRule(id="p", action=RuleAction.INCLUDE, kind=RuleKind.PORT, value="18080"),
        ScopeRule(id="x", action=RuleAction.EXCLUDE, kind=RuleKind.DOMAIN, value="vpn.lab.example"),
    ]
    e = ScopeEvaluator(rules, resolver=static_resolver({"ext.lab.example": ["198.51.100.7"]}))
    assert e.evaluate("ext.lab.example", AD, contacts_target=False).allowed
    net = e.evaluate("ext.lab.example", AD, ports="18080")
    assert not net.allowed and net.reason.startswith("resolved-address-out-of-scope")
    assert not e.evaluate("vpn.lab.example", AD, contacts_target=False).allowed
    assert not e.evaluate("other.example", AD, contacts_target=False).allowed


def _fake_dnsx(bindir: Path, *, buildinfo: bool | bytes, name: str = "dnsx") -> Path:
    """Sahte dnsx: gerçek dnsx gibi sürüm satırı basar. ``buildinfo``: True → doğru modül v1.3.1;
    bayt dizisi → bu ``mod`` satırı; False → Go yapı bilgisi yok (kabuk betiği)."""
    bindir.mkdir(parents=True, exist_ok=True)
    fake = bindir / name
    if buildinfo is True:
        buildinfo = b"mod\tgithub.com/projectdiscovery/dnsx\tv1.3.1\th1:x"
    info = (
        b": <<'GOBUILDINFO'\n\xff Go buildinf:\n" + buildinfo + b"\nGOBUILDINFO\n"
        if buildinfo
        else b""
    )
    fake.write_bytes(b"#!/bin/sh\n" + info + b"echo 'Current Version: 1.3.1' >&2\n")
    fake.chmod(0o755)
    return fake


@pytest.fixture
def no_probe(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Çalıştırılan sürüm komutlarını kaydeder (gerçekten çalıştırmaz)."""
    from orbis.execution.runner import ExecutionEngine

    calls: list[list[str]] = []

    async def probe(self: object, argv: list[str], timeout_s: float = 10.0) -> tuple[int, str]:
        calls.append(list(argv))
        return 0, "Current Version: 1.3.1"

    monkeypatch.setattr(ExecutionEngine, "probe", probe)
    return calls


async def _check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, buildinfo: bool | bytes) -> Any:
    _fake_dnsx(tmp_path / "bin", buildinfo=buildinfo)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    return await check_tool(DnsxAdapter().manifest)


async def test_dnsx_version_is_read_from_the_binary_without_running_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_probe: list[list[str]]
) -> None:
    """dnsx her çağrıda (-version dahil) ağa çıkıyor: sürüm Go yapı bilgisinden okunur."""
    r = await _check(tmp_path, monkeypatch, True)
    assert r.status is Health.OK and r.version == "1.3.1"
    assert no_probe == []  # araç hiç çalıştırılmadı
    assert any("çalıştırılmadı" in n for n in r.notes)


@pytest.mark.parametrize(
    ("buildinfo", "status", "message"),
    [
        (False, Health.FAIL, "beklenen araç değil"),  # Go ikilisi değil (ör. Python httpx CLI)
        (b"mod\tgithub.com/example/other\tv1.0.0\th1:x", Health.FAIL, "beklenen araç değil"),
        (b"mod\tgithub.com/projectdiscovery/dnsx\t(devel)\t", Health.WARN, "sürüm bilinmiyor"),
    ],
)
async def test_without_usable_buildinfo_the_binary_is_never_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_probe: list[list[str]],
    buildinfo: bool | bytes,
    status: Health,
    message: str,
) -> None:
    """Yapı bilgisi yoksa ikiliyi çalıştırmaya geri dönülmez (ağa çıkardı): sürüm bilinmiyor."""
    r = await _check(tmp_path, monkeypatch, buildinfo)
    assert no_probe == []
    assert r.status is status and r.version is None and message in r.message


async def test_go_module_ignores_netns_fallback_even_when_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_probe: list[list[str]]
) -> None:
    from orbis.plugins import health

    async def yes() -> bool:
        return True

    monkeypatch.setattr(health, "netns_available", yes)
    r = await _check(tmp_path, monkeypatch, b"mod\tgithub.com/projectdiscovery/dnsx\t(devel)\t")
    assert no_probe == [] and r.message == "sürüm bilinmiyor"


@pytest.mark.parametrize("netns", [True, False])
async def test_version_probe_offline_without_go_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_probe: list[list[str]], netns: bool
) -> None:
    """``go_module`` olmadan ``version_probe_offline``: yalnızca boş ağ ad alanında, yoksa hiç."""
    from orbis.plugins import health

    async def available() -> bool:
        return netns

    monkeypatch.setattr(health, "netns_available", available)
    _fake_dnsx(tmp_path / "bin", buildinfo=False)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    m = DnsxAdapter().manifest
    m = m.model_copy(
        update={
            "tool": m.tool.model_copy(update={"go_module": None, "version_probe_offline": True})
        }
    )
    r = await check_tool(m)
    if netns:
        assert no_probe and no_probe[0][:2] == ["unshare", "-rn"] and r.version == "1.3.1"
    else:
        assert no_probe == [] and r.status is Health.WARN and r.version is None


def test_go_build_version_parsing(tmp_path: Path) -> None:
    from orbis.execution.offline import go_build_version

    good = _fake_dnsx(tmp_path / "a", buildinfo=True)
    v = go_build_version(good, "github.com/projectdiscovery/dnsx")
    assert (v.kind, v.core, v.full) == ("ok", "1.3.1", "1.3.1")
    assert go_build_version(good, "github.com/projectdiscovery/nuclei").kind == "other"
    plain = _fake_dnsx(tmp_path / "b", buildinfo=False)
    assert go_build_version(plain, "github.com/projectdiscovery/dnsx").kind == "not-go"
    assert go_build_version(tmp_path / "yok", "x").kind == "not-go"
    pseudo = _fake_dnsx(
        tmp_path / "c",
        buildinfo=b"mod\tgithub.com/projectdiscovery/dnsx\tv3.11.2-0.20261211204330-556c98fcba39\th1:x",
    )
    v = go_build_version(pseudo, "github.com/projectdiscovery/dnsx")
    assert (v.core, v.full) == ("3.11.2", "3.11.2-0.20261211204330-556c98fcba39")


def test_simple_exec_wrapper_is_followed_without_running_it(tmp_path: Path) -> None:
    """Kali ``/usr/bin/nuclei`` gibi: ``exec /mutlak/yol "$@"`` sarmalayıcısı bir düzey izlenir."""
    from orbis.execution.offline import go_build_version

    real = _fake_dnsx(tmp_path / "share", buildinfo=True)
    wrapper = tmp_path / "bin" / "dnsx"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/sh\nexec {real} "$@"\n')
    v = go_build_version(wrapper, "github.com/projectdiscovery/dnsx")
    assert v.kind == "ok" and v.binary == str(real)
    # başka biçimler izlenmez (ör. ek argümanlı exec, göreli yol)
    other = tmp_path / "bin" / "x"
    other.write_text(f'#!/bin/sh\nexec {real} --flag "$@"\n')
    assert go_build_version(other, "github.com/projectdiscovery/dnsx").kind == "not-go"


@pytest.mark.parametrize("bad", ["-all", "-recon", "-hc", "-health-check", "-axfr"])
def test_offscope_dnsx_flags_are_forbidden(bad: str) -> None:
    """AXFR (doğrudan NS sunucularına; -all/-recon da açar) ve -hc (scanme.sh) ham argümanda yasak."""
    with pytest.raises(InputError):
        DnsxAdapter().build(
            ScanRequest(
                targets=("web.lab.example",),
                options={"resolver": "127.0.0.1:15353"},
                raw_args=(bad,),
            ),
            WD,
        )


@pytest.mark.parametrize(
    "bad", ["--r", "--proxy", "--axfr", "--all", "--recon", "--hc", "--resolver=1.1.1.1"]
)
def test_dnsx_forbidden_flags_cannot_be_bypassed_with_double_dash(bad: str) -> None:
    """Go flag paketi `-x` ile `--x`'i aynı sayar (dnsx 1.3.1'de ağsız denetlendi)."""
    with pytest.raises(InputError):
        DnsxAdapter().build(ScanRequest(targets=("lab.example",), raw_args=(bad,)), WD)
