"""Spec 17.3: kapsanmayan bir anahtar hiçbir zaman REMOVED sınıflandırılmaz."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from orbis.intelligence.diff import (
    CoverageRecord,
    DiffStatus,
    EntityKind,
    ObservationRecord,
    Snapshot,
    diff,
)
from orbis.normalize.port import format_port_ranges

IP = "192.0.2.10"
ports = st.integers(1, 200)
port_sets = st.sets(ports, max_size=12)
results = st.sampled_from(["complete", "partial", "failed"])
ranges = st.lists(st.tuples(ports, ports).map(lambda t: (min(t), max(t))), min_size=1, max_size=3)


def services(open_ports: set[int], closed: set[int]) -> list[ObservationRecord]:
    out = [
        ObservationRecord(
            "service", f"{IP}:tcp/{p}", {"state": "open", "port": p, "name": "x"}, "nmap_xml@1"
        )
        for p in sorted(open_ports)
    ]
    out += [
        ObservationRecord(
            "service", f"{IP}:tcp/{p}", {"state": "closed", "port": p, "name": "x"}, "nmap_xml@1"
        )
        for p in sorted(closed - open_ports)
    ]
    return out


coverage = st.lists(
    st.tuples(ranges, results).map(
        lambda t: CoverageRecord(
            IP, "tcp_ports", "ports:" + format_port_ranges(tuple(sorted(t[0]))), t[1]
        )
    ),
    max_size=3,
)


def complete_ports(cov: list[CoverageRecord]) -> set[int]:
    out: set[int] = set()
    for c in cov:
        if c.result != "complete":
            continue
        for part in c.domain.removeprefix("ports:").split(","):
            lo, _, hi = part.partition("-")
            out.update(range(int(lo), int(hi or lo) + 1))
    return out


@settings(max_examples=300)
@given(port_sets, port_sets, port_sets, coverage, coverage)
def test_uncovered_never_removed(
    old_open: set[int],
    new_open: set[int],
    new_closed: set[int],
    old_cov: list[CoverageRecord],
    new_cov: list[CoverageRecord],
) -> None:
    old = Snapshot("o", services(old_open, set()), old_cov)
    new = Snapshot("n", services(new_open, new_closed), new_cov)
    covered = complete_ports(new_cov)
    for e in diff(old, new).entries:
        port = int(e.key.rsplit("/", 1)[1])
        if e.status is DiffStatus.REMOVED:
            assert port in covered, e


@given(port_sets, coverage)
def test_without_new_coverage_nothing_is_removed(
    old_open: set[int], old_cov: list[CoverageRecord]
) -> None:
    r = diff(Snapshot("o", services(old_open, set()), old_cov), Snapshot("n", [], []))
    assert all(e.status is DiffStatus.UNVERIFIED for e in r.entries)


@given(port_sets, port_sets, coverage, coverage)
def test_new_requires_old_coverage(
    old_open: set[int],
    new_open: set[int],
    old_cov: list[CoverageRecord],
    new_cov: list[CoverageRecord],
) -> None:
    old = Snapshot("o", services(old_open, set()), old_cov)
    new = Snapshot("n", services(new_open, set()), new_cov)
    covered_old = complete_ports(old_cov)
    for e in diff(old, new, kinds=[EntityKind.SERVICE]).entries:
        port = int(e.key.rsplit("/", 1)[1])
        if e.status is DiffStatus.NEW:
            assert port in covered_old
        if e.status is DiffStatus.NEW_FIRST_COVERAGE:
            assert port not in covered_old


@given(port_sets, coverage)
def test_self_diff_is_unchanged(open_ports: set[int], cov: list[CoverageRecord]) -> None:
    s = Snapshot("s", services(open_ports, set()), cov)
    assert all(e.status is DiffStatus.UNCHANGED for e in diff(s, s).entries)
