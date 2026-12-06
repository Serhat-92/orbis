"""Scan Diff Engine (spec 9): statüler, covers() kuralları ve önemli nitelikler."""

from __future__ import annotations

from typing import Any

from orbis.intelligence.diff import (
    CoverageRecord,
    DiffStatus,
    EntityKind,
    ObservationRecord,
    Snapshot,
    diff,
)

IP = "192.0.2.10"
BASE = "http://192.0.2.10/"
WL_A = "wordlist:sha256:aaaa"
WL_B = "wordlist:sha256:bbbb"


def svc(port: int, state: str = "open", **attrs: Any) -> ObservationRecord:
    a = {"ip": IP, "transport": "tcp", "port": port, "state": state, "name": "http"}
    a.update(attrs)
    return ObservationRecord("service", f"{IP}:tcp/{port}", a, "nmap_xml@1")


def ep(path: str, status: int = 200, length: int | None = 100, **attrs: Any) -> ObservationRecord:
    url = BASE.rstrip("/") + path
    a = {
        "url": url,
        "status_code": status,
        "content_length": length,
        "title": None,
        "redirect_to": None,
    }
    a.update(attrs)
    return ObservationRecord("endpoint", url, a, "ffuf_json@1")


def tech(name: str, version: str | None, parser: str = "whatweb_json@1") -> ObservationRecord:
    return ObservationRecord(
        "technology", f"{BASE}#{name}", {"url": BASE, "name": name, "version": version}, parser
    )


def host(state: str = "up", ip: str = IP) -> ObservationRecord:
    return ObservationRecord("host", ip, {"ip": ip, "state": state}, "nmap_xml@1")


def cov(check: str, domain: str, target: str = IP, result: str = "complete") -> CoverageRecord:
    return CoverageRecord(target, check, domain, result)


def snap(label: str, obs: list[ObservationRecord], coverage: list[CoverageRecord]) -> Snapshot:
    return Snapshot(label, obs, coverage)


def statuses(old: Snapshot, new: Snapshot, kind: EntityKind | None = None) -> dict[str, DiffStatus]:
    return {e.key: e.status for e in diff(old, new).entries if kind is None or e.kind is kind}


# ------------------------------------------------------------------- servisler


def test_new_vs_new_first_coverage() -> None:
    old = snap("o", [svc(80)], [cov("tcp_ports", "ports:1-1000")])
    new = snap("n", [svc(80), svc(3306)], [cov("tcp_ports", "ports:1-65535")])
    assert (
        statuses(old, new)[f"{IP}:tcp/3306"] is DiffStatus.NEW_FIRST_COVERAGE
    )  # eski 3306'yı taramadı
    new2 = snap("n", [svc(80), svc(443)], [cov("tcp_ports", "ports:1-1000")])
    assert statuses(old, new2)[f"{IP}:tcp/443"] is DiffStatus.NEW


def test_narrow_rescan_is_unverified_never_removed() -> None:
    """Faz 3 bitti tanımı: dar kapsamlı ikinci tarama, kapsamadığı servisleri UNVERIFIED gösterir."""
    old = snap("o", [svc(22, name="ssh"), svc(80)], [cov("tcp_ports", "ports:1-1000")])
    new = snap("n", [svc(80)], [cov("tcp_ports", "ports:80")])
    st = statuses(old, new)
    assert st[f"{IP}:tcp/22"] is DiffStatus.UNVERIFIED
    assert st[f"{IP}:tcp/80"] is DiffStatus.UNCHANGED


def test_removed_only_when_port_completely_covered() -> None:
    old = snap("o", [svc(22), svc(80)], [cov("tcp_ports", "ports:1-1000")])
    new = snap("n", [svc(80)], [cov("tcp_ports", "ports:1-1000")])
    assert statuses(old, new)[f"{IP}:tcp/22"] is DiffStatus.REMOVED
    for result in ("partial", "failed"):
        partial = snap("n", [svc(80)], [cov("tcp_ports", "ports:1-1000", result=result)])
        assert statuses(old, partial)[f"{IP}:tcp/22"] is DiffStatus.UNVERIFIED


def test_unresolvable_domain_never_counts_as_coverage() -> None:
    old = snap("o", [svc(22)], [cov("tcp_ports", "top:1000")])
    new = snap("n", [], [cov("tcp_ports", "top:1000")])
    assert statuses(old, new)[f"{IP}:tcp/22"] is DiffStatus.UNVERIFIED


def test_host_down_makes_services_unverified() -> None:
    old = snap("o", [host(), svc(22)], [cov("tcp_ports", "ports:1-1000")])
    new = snap("n", [], [cov("tcp_ports", "ports:1-1000", result="failed")])
    assert statuses(old, new)[f"{IP}:tcp/22"] is DiffStatus.UNVERIFIED


def test_multi_scan_snapshot_complete_wins_over_failed() -> None:
    old = snap("o", [svc(22)], [cov("tcp_ports", "ports:22")])
    new = snap(
        "n",
        [],
        [cov("tcp_ports", "ports:22", result="failed"), cov("tcp_ports", "ports:1-100")],
    )
    assert statuses(old, new)[f"{IP}:tcp/22"] is DiffStatus.REMOVED


def test_explicit_closed_is_a_state_change() -> None:
    old = snap("o", [svc(22)], [cov("tcp_ports", "ports:22")])
    new = snap("n", [svc(22, state="closed")], [cov("tcp_ports", "ports:22")])
    e = next(x for x in diff(old, new).entries if x.key.endswith("/22"))
    assert e.status is DiffStatus.CHANGED and "open → closed" in e.detail
    back = diff(new, old).entries
    assert next(x for x in back if x.key.endswith("/22")).status is DiffStatus.CHANGED


def test_version_change_and_noise() -> None:
    c = [cov("tcp_ports", "ports:80")]
    old = snap("o", [svc(80, product="Apache httpd", version="2.4.41", extra="(Ubuntu)")], c)
    new = snap("n", [svc(80, product="Apache httpd", version="2.4.52", extra="(Debian)")], c)
    e = diff(old, new).entries[0]
    assert e.status is DiffStatus.CHANGED and e.detail == "Apache httpd 2.4.41 → 2.4.52"
    noise = snap("n", [svc(80, product="Apache httpd", version="2.4.41", extra="farklı")], c)
    assert diff(old, noise).entries[0].status is DiffStatus.UNCHANGED  # extra gürültü


# -------------------------------------------------------------------- endpoint


def test_endpoint_removed_only_with_same_wordlist() -> None:
    old = snap("o", [ep("/admin/"), ep("/backup/")], [cov("web_paths", WL_A, target=BASE)])
    same = snap("n", [ep("/admin/")], [cov("web_paths", WL_A, target=BASE)])
    other = snap("n", [ep("/admin/")], [cov("web_paths", WL_B, target=BASE)])
    assert statuses(old, same)[BASE + "backup/"] is DiffStatus.REMOVED
    assert statuses(old, other)[BASE + "backup/"] is DiffStatus.UNVERIFIED
    # Farklı temel URL'deki keşif bu yolu kapsamaz
    elsewhere = snap("n", [], [cov("web_paths", WL_A, target="http://192.0.2.10/api/")])
    assert statuses(old, elsewhere)[BASE + "backup/"] is DiffStatus.UNVERIFIED


def test_endpoint_new_needs_same_wordlist_in_old() -> None:
    old = snap("o", [], [cov("web_paths", WL_B, target=BASE)])
    new = snap("n", [ep("/admin/")], [cov("web_paths", WL_A, target=BASE)])
    assert statuses(old, new)[BASE + "admin/"] is DiffStatus.NEW_FIRST_COVERAGE
    old2 = snap("o", [], [cov("web_paths", WL_A, target=BASE)])
    assert statuses(old2, new)[BASE + "admin/"] is DiffStatus.NEW


def test_endpoint_attributes_and_length_tolerance() -> None:
    c = [cov("web_paths", WL_A, target=BASE)]
    old = snap("o", [ep("/admin/", 200, 1000)], c)
    assert diff(old, snap("n", [ep("/admin/", 403, 1000)], c)).entries[0].detail == (
        "status_code: 200 → 403"
    )
    assert diff(old, snap("n", [ep("/admin/", 200, 1050)], c)).entries[0].status is (
        DiffStatus.UNCHANGED  # %5 dalgalanma: dinamik içerik
    )
    assert diff(old, snap("n", [ep("/admin/", 200, 1200)], c)).entries[0].status is (
        DiffStatus.CHANGED
    )


def test_exact_url_probe_covers_that_url_only() -> None:
    old = snap("o", [ep("/"), ep("/admin/")], [])
    new = snap("n", [], [cov("http_probe", "default", target=BASE)])
    st = statuses(old, new)
    assert st[BASE] is DiffStatus.REMOVED
    assert st[BASE + "admin/"] is DiffStatus.UNVERIFIED


# ------------------------------------------------------------------ teknoloji


def test_technology_version_and_tool_specific_coverage() -> None:
    web_tech = [cov("web_tech", "aggression:1", target=BASE)]
    old = snap("o", [tech("nginx", "1.27.4")], web_tech)
    assert diff(old, snap("n", [tech("nginx", "1.27.5")], web_tech)).entries[0].status is (
        DiffStatus.CHANGED
    )
    assert statuses(old, snap("n", [], web_tech))[f"{BASE}#nginx"] is DiffStatus.REMOVED
    # WhatWeb'in gördüğü teknoloji, yalnızca httpx yoklamasıyla "kaldırıldı" sayılmaz
    httpx_only = snap("n", [], [cov("http_probe", "default", target=BASE)])
    assert statuses(old, httpx_only)[f"{BASE}#nginx"] is DiffStatus.UNVERIFIED


# ----------------------------------------------------------------------- host


def test_host_discovery() -> None:
    old = snap("o", [host()], [cov("host_discovery", "default", target="192.0.2.0/24")])
    gone = snap("n", [host("down")], [cov("host_discovery", "default", target="192.0.2.0/24")])
    assert statuses(old, gone, EntityKind.HOST)[IP] is DiffStatus.REMOVED
    assert statuses(old, snap("n", [], []), EntityKind.HOST)[IP] is DiffStatus.UNVERIFIED


def test_coverage_summary_and_counts() -> None:
    old = snap("o", [svc(80)], [cov("tcp_ports", "ports:80"), cov("udp_ports", "ports:161")])
    new = snap("n", [svc(80)], [cov("tcp_ports", "ports:80"), cov("web_tech", "x", target=BASE)])
    r = diff(old, new)
    assert r.coverage_summary == [
        ("tcp_ports", "her ikisi"),
        ("udp_ports", "yalnızca eski"),
        ("web_tech", "yalnızca yeni"),
    ]
    assert r.counts()[DiffStatus.UNCHANGED] == 1


def test_identical_snapshots_are_unchanged() -> None:
    obs = [host(), svc(22), svc(80), ep("/admin/"), tech("nginx", "1.27.5")]
    c = [cov("tcp_ports", "ports:1-1000"), cov("web_paths", WL_A, target=BASE)]
    r = diff(snap("o", obs, c), snap("n", obs, c))
    assert {e.status for e in r.entries} == {DiffStatus.UNCHANGED}
