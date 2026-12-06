"""Spec 17.3: normalize(normalize(x)) == normalize(x)."""

from __future__ import annotations

import ipaddress

from hypothesis import assume, given
from hypothesis import strategies as st

from orbis.core.exceptions import InvalidTargetError
from orbis.normalize import normalize_cidr, normalize_hostname, normalize_ip, normalize_url

label = st.from_regex(r"[A-Za-z0-9]([A-Za-z0-9-]{0,20}[A-Za-z0-9])?", fullmatch=True)
hostnames = st.lists(label, min_size=1, max_size=4).map(".".join)


@given(st.ip_addresses())
def test_ip_idempotent(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    once = normalize_ip(str(addr))
    assert normalize_ip(once) == once


@given(st.ip_addresses(v=4), st.integers(0, 32))
def test_cidr_idempotent(addr: ipaddress.IPv4Address, prefix: int) -> None:
    once = normalize_cidr(f"{addr}/{prefix}")
    assert normalize_cidr(once) == once
    assert ipaddress.ip_address(str(addr)) in ipaddress.ip_network(once)


@given(hostnames)
def test_hostname_idempotent(name: str) -> None:
    try:
        once = normalize_hostname(name)
    except InvalidTargetError:
        return
    assert normalize_hostname(once) == once
    assert once == once.lower()


@given(st.text(min_size=1, max_size=40))
def test_hostname_never_crashes(name: str) -> None:
    try:
        once = normalize_hostname(name)
    except InvalidTargetError:
        return
    assert normalize_hostname(once) == once
    assert once.isascii()


@given(
    st.sampled_from(["http", "HTTP", "https"]),
    hostnames,
    st.one_of(st.none(), st.integers(1, 65535)),
    st.lists(st.sampled_from(["a", "b", ".", "..", "%7e", "%2F", "x y"]), max_size=5),
    st.booleans(),
)
def test_url_idempotent(
    scheme: str, host: str, port: int | None, segs: list[str], trailing: bool
) -> None:
    path = "/" + "/".join(segs) + ("/" if trailing else "")
    netloc = host if port is None else f"{host}:{port}"
    try:
        once = normalize_url(f"{scheme}://{netloc}{path}?q=1#frag")
    except InvalidTargetError:
        assume(False)
        return
    assert normalize_url(once.key).key == once.key


@given(hostnames)
def test_apex_is_idempotent_and_suffix(name: str) -> None:
    from orbis.normalize.hostname import apex_of

    try:
        canon = normalize_hostname(name)
    except InvalidTargetError:
        return
    apex = apex_of(canon)
    assert apex_of(apex) == apex
    assert canon == apex or canon.endswith("." + apex)
