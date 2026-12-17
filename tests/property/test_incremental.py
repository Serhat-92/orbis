"""Artımlı türetme eşdeğerliği (Faz 7 dal 6).

Taramalardan sonra türetme artımlıdır: yalnızca yeni gözlemler ve dokundukları kayıtlar yeniden
değerlendirilir. İki özellik:

1. **Parça parça = tek seferde:** aynı kayıt dizisi ardışık parçalar hâlinde (her parça ayrı bir
   tarama) içe aktarıldığında türetilmiş durum, tek dosyada içe aktarılmasıyla aynıdır.
2. **Artımlı = tam yeniden hesap:** taramalar araç sırası karışık içe aktarıldıktan sonra
   ``orbis workspace rebuild`` (tam yeniden değerlendirme) hiçbir şeyi değiştirmez.

Karşılaştırılan durum: host, servis (çelişkiler dahil), uç nokta, teknoloji, ad, çözümleme,
bulgu (parmak izine göre) ve kapsam durumları. Kısa kimlikler (``F-0001``) varış sırasını izler;
karşılaştırmaya girmez. Ağ yok: dosyalar sentetik (198.18.0.0/15).
"""

from __future__ import annotations

import itertools
import json
import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction
from orbis.storage.tables import (
    Endpoint,
    EntityObservation,
    Finding,
    Host,
    Hostname,
    HostnameResolution,
    Service,
    Technology,
)

PORTS = (
    (22, "ssh", "OpenSSH", ("9.6", "9.7")),
    (80, "http", "nginx", ("1.27.5", "1.26.0")),
    (8080, "http-proxy", "Apache httpd", ("2.4.62", "2.4.58")),
)
PATHS = ("admin", "login", ".git", "backup", "index.html")
T0 = 1_765_000_000

NmapRec = tuple[int, tuple[tuple[int, int], ...]]  # (host, ((port idx, sürüm idx), …))
HttpxRec = tuple[int, int, int, int, int, int]  # (host, port idx, yol, durum, başlık, sürüm)

nmap_rec = st.tuples(
    st.integers(0, 4),
    st.lists(
        st.tuples(st.integers(0, 2), st.integers(0, 1)), max_size=3, unique_by=lambda x: x[0]
    ).map(tuple),
)
httpx_rec = st.tuples(
    st.integers(0, 4),
    st.sampled_from((1, 2)),
    st.integers(0, len(PATHS) - 1),
    st.sampled_from((200, 403, 404)),
    st.integers(0, 2),
    st.integers(0, 1),
)


def ip(i: int) -> str:
    return f"198.18.0.{i + 1}"


def nmap_file(path: Path, recs: Sequence[tuple[int, NmapRec]]) -> Path:
    out = [f'<?xml version="1.0"?>\n<nmaprun scanner="nmap" args="nmap -sV" start="{T0}">\n']
    for t, (h, ports) in recs:
        out.append(
            f'<host starttime="{T0 + t}" endtime="{T0 + t}"><status state="up" reason="x"/>'
            f'<address addr="{ip(h)}" addrtype="ipv4"/>'
            f'<hostnames><hostname name="h{h}.bench.example" type="PTR"/></hostnames><ports>'
        )
        for pi, vi in ports:
            port, name, product, versions = PORTS[pi]
            out.append(
                f'<port protocol="tcp" portid="{port}"><state state="open" reason="x"/>'
                f'<service name="{name}" product="{product}" version="{versions[vi]}" '
                f'method="probed" conf="10"/></port>'
            )
        out.append("</ports></host>\n")
    out.append(f'<runstats><finished time="{T0}" exit="success"/></runstats></nmaprun>\n')
    path.write_text("".join(out))
    return path


def httpx_file(path: Path, recs: Sequence[HttpxRec]) -> Path:
    lines = []
    for h, pi, wi, status, title, vi in recs:
        port = PORTS[pi][0]
        url = f"http://{ip(h)}:{port}/{PATHS[wi]}"
        lines.append(
            json.dumps(
                {
                    "url": url,
                    "input": url,
                    "host": ip(h),
                    "port": str(port),
                    "scheme": "http",
                    "status_code": status,
                    "content_length": 100 + title,
                    "title": f"T{title}",
                    "webserver": f"nginx/{PORTS[1][3][vi]}",
                    "tech": [f"Nginx:{PORTS[1][3][vi]}"],
                    "failed": False,
                }
            )
        )
    path.write_text("\n".join(lines) + "\n")
    return path


@contextmanager
def workspace(root: Path, name: str) -> Iterator[Application]:
    app = Application(resolver=None)
    app.workspaces.init(name)
    app.workspaces.use(name)
    app.scope.add_rule(
        app.scope.build_rule(
            "198.18.0.0/30", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    try:
        yield app
    finally:
        app.close()


def state(app: Application, *, times: bool) -> dict[str, Any]:
    def t(*values: Any) -> tuple[Any, ...]:
        return tuple(str(v) for v in values) if times else ()

    with app.db.session() as s:
        hosts = {h.id: h.ip for h in s.scalars(select(Host))}
        svcs = {
            sv.id: (hosts[sv.host_id], sv.transport, sv.port) for sv in s.scalars(select(Service))
        }
        eps = {e.id: e.url for e in s.scalars(select(Endpoint))}
        names = {n.id: n.name for n in s.scalars(select(Hostname))}
        out: dict[str, Any] = {
            "hosts": {
                h.ip: (
                    h.state,
                    tuple(h.hostnames or []),
                    h.scope_status,
                    *t(h.first_seen, h.last_seen),
                )
                for h in s.scalars(select(Host))
            },
            "services": {
                svcs[sv.id]: (
                    sv.state,
                    sv.name,
                    sv.product,
                    sv.version,
                    sv.extra,
                    sv.tunnel,
                    tuple(sv.conflicts or []),
                    *t(sv.first_seen, sv.last_seen),
                )
                for sv in s.scalars(select(Service))
            },
            "endpoints": {
                e.url: (
                    svcs.get(e.service_id) if e.service_id else None,
                    e.status_code,
                    e.content_length,
                    e.title,
                    e.redirect_to,
                    tuple(e.params or []),
                    *t(e.first_seen, e.last_seen),
                )
                for e in s.scalars(select(Endpoint))
            },
            "technologies": {
                (eps[x.endpoint_id], x.name): (x.version, x.category, *t(x.first_seen, x.last_seen))
                for x in s.scalars(select(Technology))
            },
            "hostnames": {
                n.name: (n.scope_status, n.wildcard, *t(n.first_seen, n.last_seen))
                for n in s.scalars(select(Hostname))
            },
            "resolutions": sorted(
                (
                    names[r.hostname_id],
                    hosts[r.host_id],
                    r.record_type,
                    *t(r.first_seen, r.last_seen),
                )
                for r in s.scalars(select(HostnameResolution))
            ),
            "findings": {
                f.fingerprint: (
                    f.type,
                    f.source_id,
                    f.severity,
                    f.confidence,
                    f.status,
                    f.location,
                    hosts.get(f.host_id or ""),
                    svcs.get(f.service_id or ""),
                    eps.get(f.endpoint_id or ""),
                    *t(f.first_seen, f.last_seen),
                )
                for f in s.scalars(select(Finding))
            },
        }
        if times:  # aynı workspace: gözlem bağlantıları da birebir
            out["links"] = sorted(
                (e.entity_type, e.entity_id, e.observation_id)
                for e in s.scalars(select(EntityObservation))
            )
    return out


def cuts(n: int) -> st.SearchStrategy[list[int]]:
    return st.lists(st.integers(1, max(1, n - 1)), max_size=3, unique=True).map(sorted)


def split(seq: Sequence[Any], points: Sequence[int]) -> list[list[Any]]:
    bounds = [0, *(p for p in points if 0 < p < len(seq)), len(seq)]
    return [list(seq[a:b]) for a, b in itertools.pairwise(bounds) if b > a]


SETTINGS = settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


@pytest.fixture
def home(isolated_home: Path) -> Path:
    return isolated_home


@SETTINGS
@given(
    nmaps=st.lists(nmap_rec, min_size=1, max_size=8),
    httpxs=st.lists(httpx_rec, min_size=1, max_size=10),
    data=st.data(),
)
def test_piecewise_import_equals_single_import(
    home: Path, nmaps: list[NmapRec], httpxs: list[HttpxRec], data: st.DataObject
) -> None:
    files = home / "files"
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir()
    timed = list(enumerate(nmaps))  # gözlem zamanı dizideki sıra: iki yolda da aynı
    nmap_parts = split(timed, data.draw(cuts(len(timed))))
    httpx_parts = split(httpxs, data.draw(cuts(len(httpxs))))

    with workspace(home, "single") as one:
        one.scans.import_file("nmap", nmap_file(files / "all.xml", timed))
        one.scans.import_file("httpx", httpx_file(files / "all.jsonl", httpxs))
        expected = state(one, times=False)
    with workspace(home, "parts") as parts:
        for i, part in enumerate(nmap_parts):
            parts.scans.import_file("nmap", nmap_file(files / f"n{i}.xml", part))
        for i, part in enumerate(httpx_parts):
            parts.scans.import_file("httpx", httpx_file(files / f"h{i}.jsonl", part))
        assert state(parts, times=False) == expected
    for name in ("single", "parts"):
        shutil.rmtree(home / "data" / "workspaces" / name)


@SETTINGS
@given(
    nmaps=st.lists(nmap_rec, min_size=1, max_size=8),
    httpxs=st.lists(httpx_rec, min_size=1, max_size=10),
    data=st.data(),
)
def test_incremental_equals_full_rebuild(
    home: Path, nmaps: list[NmapRec], httpxs: list[HttpxRec], data: st.DataObject
) -> None:
    files = home / "files"
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir()
    timed = list(enumerate(nmaps))
    parts: list[tuple[str, list[Any]]] = [
        ("nmap", p) for p in split(timed, data.draw(cuts(len(timed))))
    ]
    hparts = [("httpx", p) for p in split(httpxs, data.draw(cuts(len(httpxs))))]
    # Araçlar karışık sırada (her aracın kendi sırası korunur)
    order = data.draw(st.permutations([*["n"] * len(parts), *["h"] * len(hparts)]))
    seq, ni, hi = [], iter(parts), iter(hparts)
    for k in order:
        seq.append(next(ni) if k == "n" else next(hi))

    with workspace(home, "inc") as app:
        for i, (tool, part) in enumerate(seq):
            if tool == "nmap":
                app.scans.import_file("nmap", nmap_file(files / f"{i}.xml", part))
            else:
                app.scans.import_file("httpx", httpx_file(files / f"{i}.jsonl", part))
        incremental = state(app, times=True)
        app.scans.rebuild()
        assert state(app, times=True) == incremental
    shutil.rmtree(home / "data" / "workspaces" / "inc")


def test_rebuild_keeps_user_decisions(isolated_home: Path, tmp_path: Path) -> None:
    """Tam yeniden hesap kullanıcı kararlarını korur: bulgu durumu, birleştirme."""
    with workspace(isolated_home, "keep") as app:
        app.scans.import_file(
            "nmap", nmap_file(tmp_path / "n.xml", [(0, (0, ((1, 0),))), (1, (1, ((1, 0),)))])
        )
        app.scans.import_file(
            "httpx", httpx_file(tmp_path / "h.jsonl", [(0, 1, 0, 200, 0, 0), (0, 1, 2, 200, 0, 0)])
        )
        (f,) = [x for x in app.findings.query(None, None)][:1]
        app.findings.set_status(f.short_id, "false_positive", "test")
        app.curation.merge(ip(0), ip(1))
        before = state(app, times=True)
        app.scans.rebuild()
        assert state(app, times=True) == before
        assert {x.short_id: x.status for x in app.findings.query(None, None)}[
            f.short_id
        ] == "false_positive"
        assert app.inventory.show(ip(1)).merged_into == ip(0)
