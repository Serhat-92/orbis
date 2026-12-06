"""DNSx adaptörü: argv, wildcard sondası, çözücü doğrulama, zararlı bayraklar, kapsam."""

from __future__ import annotations

from pathlib import Path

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


async def test_doctor_reads_dnsx_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "dnsx"
    fake.write_text(
        "#!/usr/bin/env python3\nimport sys\nprint('[\\x1b[34mINF\\x1b[0m] Current Version: 1.3.1', file=sys.stderr)\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:/usr/bin:/bin")
    r = await check_tool(DnsxAdapter().manifest)
    assert r.status is Health.OK and r.version == "1.3.1"
