"""Coverage kayıtları (spec 9.2): sonuç eşlemesi ve Nmap'in scaninfo tabanlı kayıtları."""

from __future__ import annotations

import pytest

from orbis.core.models.enums import ParseStatus, ScanState
from orbis.intelligence.coverage import coverage_result, nmap_claims
from orbis.parsers.base import ParseContext, get_parser
from tests.conftest import FIXTURES


@pytest.mark.parametrize(
    ("state", "parse", "expected"),
    [
        (ScanState.COMPLETED, ParseStatus.OK, "complete"),
        (ScanState.COMPLETED, ParseStatus.PARTIAL, "partial"),
        (ScanState.TIMEOUT, ParseStatus.OK, "partial"),  # yarıda kalan tarama asla complete değil
        (ScanState.CANCELLED, ParseStatus.OK, "partial"),
        (ScanState.FAILED, ParseStatus.OK, "failed"),
        (ScanState.COMPLETED, ParseStatus.FAILED, "failed"),
    ],
)
def test_coverage_result(state: ScanState, parse: ParseStatus, expected: str) -> None:
    assert coverage_result(state, parse) == expected


def observations(rel: str):  # type: ignore[no-untyped-def]
    return get_parser("nmap_xml@1").parse(FIXTURES / rel, ParseContext("t")).observations


def as_set(claims):  # type: ignore[no-untyped-def]
    return {(c.target, c.check, c.domain, c.result) for c in claims}


def test_real_lab_scan_uses_scaninfo_ports() -> None:
    argv = ["nmap", "-sV", "-p", "12222,18080", "--", "192.0.2.10"]
    claims = as_set(nmap_claims(["192.0.2.10"], argv, observations("nmap/7.993/lab_services.xml")))
    assert claims == {
        ("192.0.2.10", "tcp_ports", "ports:12222,18080", None),
        ("192.0.2.10", "service_version", "ports:12222,18080", None),
        ("192.0.2.10", "host_discovery", "default", None),
    }


def test_unresponsive_ip_target_is_failed() -> None:
    claims = as_set(
        nmap_claims(
            ["192.0.2.10", "192.0.2.99"],
            ["nmap", "-Pn"],
            observations("nmap/7.993/lab_services.xml"),
        )
    )
    assert ("192.0.2.99", "tcp_ports", "ports:12222,18080", "failed") in claims
    assert ("192.0.2.99", "host_discovery", "skipped:-Pn", None) in claims
    assert ("192.0.2.10", "service_version", "ports:12222,18080", None) not in claims  # -sV yok


def test_cidr_target_records_each_responding_host() -> None:
    obs = observations("synthetic/nmap/7.95/basic_services.xml")
    claims = as_set(nmap_claims(["192.0.2.0/24"], ["nmap", "-sV"], obs))
    hosts = {t for t, check, _d, _r in claims if check == "tcp_ports"}
    assert hosts == {"192.0.2.10", "192.0.2.11"}
    assert ("192.0.2.0/24", "host_discovery", "default", None) in claims


def test_import_without_command_line() -> None:
    claims = as_set(nmap_claims((), (), observations("nmap/7.993/no_open_ports.xml")))
    assert claims == {("192.0.2.20", "tcp_ports", "ports:1-10", None)}
