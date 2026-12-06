from __future__ import annotations

import pytest

from orbis.core.exceptions import InvalidTargetError
from orbis.normalize import (
    TargetKind,
    classify_target,
    normalize_cidr,
    normalize_hostname,
    normalize_ip,
    normalize_port,
    normalize_url,
    parse_port_spec,
)
from orbis.normalize.hostname import apex_of


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.10.10.5", "10.10.10.5"),
        ("2001:DB8:0:0::1", "2001:db8::1"),
        ("::ffff:192.0.2.1", "192.0.2.1"),
    ],
)
def test_ip(raw: str, expected: str) -> None:
    assert normalize_ip(raw) == expected


@pytest.mark.parametrize(
    "raw", ["010.010.010.005", "1.2.3", "fe80::1%eth0", " 1.2.3.4", "", "256.1.1.1"]
)
def test_ip_rejects(raw: str) -> None:
    with pytest.raises(InvalidTargetError):
        normalize_ip(raw)


def test_cidr_reduced_to_network() -> None:
    assert normalize_cidr("10.0.0.5/24") == "10.0.0.0/24"
    assert normalize_cidr("2001:db8::1/64") == "2001:db8::/64"
    with pytest.raises(InvalidTargetError):
        normalize_cidr("10.0.0.0/33")
    with pytest.raises(InvalidTargetError):
        normalize_cidr("10.0.0.0/024")


def test_hostname_idn_and_case() -> None:
    assert normalize_hostname("WWW.Örnek.com.") == "www.xn--rnek-4qa.com"
    assert normalize_hostname("app.example.com") == "app.example.com"


@pytest.mark.parametrize(
    "raw",
    [
        "-iL",
        "a..b",
        "exa mple.com",
        "-bad.com",
        "bad-.com",
        "1.2.3.4444",
        "a" * 64 + ".com",
        "x;y.com",
    ],
)
def test_hostname_rejects(raw: str) -> None:
    with pytest.raises(InvalidTargetError):
        normalize_hostname(raw)


def test_port() -> None:
    assert normalize_port("80/TCP") == ("tcp", 80)
    assert normalize_port(443) == ("tcp", 443)
    for bad in ("0", "65536", "80/foo", "abc"):
        with pytest.raises(InvalidTargetError):
            normalize_port(bad)


def test_port_spec_merges() -> None:
    assert parse_port_spec("443,80,81-90,85") == ((80, 90), (443, 443))
    with pytest.raises(InvalidTargetError):
        parse_port_spec("90-80")


def test_url_spec_example() -> None:
    u = normalize_url("HTTP://Example.com:80/a/./b/?id=1#x")
    assert u.key == "http://example.com/a/b/"
    assert u.params == frozenset({"id"})


def test_url_trailing_slash_preserved() -> None:
    assert (
        normalize_url("http://example.com/admin").key
        != normalize_url("http://example.com/admin/").key
    )


def test_url_misc() -> None:
    assert normalize_url("https://example.com:8443").key == "https://example.com:8443/"
    assert normalize_url("http://[2001:DB8::1]/").key == "http://[2001:db8::1]/"
    assert normalize_url("http://example.com/%7euser/%2f").key == "http://example.com/~user/%2F"
    assert normalize_url("http://example.com/a/../../b").key == "http://example.com/b"
    for bad in (
        "ftp://example.com/",
        "http://user:pass@example.com/",
        "http:///x",
        "http://exa mple.com/",
    ):
        with pytest.raises(InvalidTargetError):
            normalize_url(bad)


@pytest.mark.parametrize(
    ("raw", "kind", "value"),
    [
        ("10.0.0.1", TargetKind.IP, "10.0.0.1"),
        ("10.0.0.0/24", TargetKind.CIDR, "10.0.0.0/24"),
        ("App.Example.com", TargetKind.HOSTNAME, "app.example.com"),
        ("https://Example.com/x", TargetKind.URL, "https://example.com/x"),
    ],
)
def test_classify(raw: str, kind: TargetKind, value: str) -> None:
    t = classify_target(raw)
    assert (t.kind, t.value) == (kind, value)


def test_classify_rejects_option_like() -> None:
    with pytest.raises(InvalidTargetError):
        classify_target("-oN")
    with pytest.raises(InvalidTargetError):
        classify_target("010.0.0.1")


def test_apex() -> None:
    assert apex_of("A.B.Lab.Example.") == "lab.example"
    assert apex_of("lab.example") == "lab.example"
    assert apex_of("localhost") == "localhost"
    assert apex_of("WWW.Örnek.com") == "xn--rnek-4qa.com"
