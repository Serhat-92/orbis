"""tests/netguard.py strace ayrıştırıcısı (saf; ağ ad alanı gerekmez)."""

from __future__ import annotations

from tests.netguard import OfflineRun, parse

TRACE = """\
100 connect(3, {sa_family=AF_INET6, sin6_port=htons(53), sin6_flowinfo=htonl(0), inet_pton(AF_INET6, "2001:4860:4860::8888", &sin6_addr), sin6_scope_id=0}, 28) = -1 ENETUNREACH (Network is unreachable)
100 write(3, "x", 1) = 1
100 connect(4, {sa_family=AF_INET, sin_port=htons(18080), sin_addr=inet_addr("127.0.0.1")}, 16) = -1 EINPROGRESS (Operation now in progress)
100 write(4, "GET / HTTP/1.1", 14) = 14
100 close(4) = 0
100 write(4, "log", 3) = 3
101 connect(5, {sa_family=AF_INET, sin_port=htons(443), sin_addr=inet_addr("192.0.2.1")}, 16) = -1 EINPROGRESS (Operation now in progress)
101 write(5, "\\x16\\x03", 2) = 2
101 sendto(6, "q", 1, 0, {sa_family=AF_INET, sin_port=htons(53), sin_addr=inet_addr("192.0.2.53")}, 16) = 1
102 connect(7, {sa_family=AF_UNIX, sun_path="/run/x"}, 110) = 0
"""


def test_parse_tracks_fds_and_failures() -> None:
    got = [(a.call, a.host, a.port) for a in parse(TRACE)]
    assert got == [
        ("connect", "2001:4860:4860::8888", 53),  # başarısız: fd bağlanmaz, write(3) sayılmaz
        ("connect", "127.0.0.1", 18080),
        ("write", "127.0.0.1", 18080),  # close(4) sonrası write(4) sayılmaz
        ("connect", "192.0.2.1", 443),
        ("write", "192.0.2.1", 443),
        ("sendto", "192.0.2.53", 53),
    ]


def test_external_and_allowance() -> None:
    run = OfflineRun(0, "", "", parse(TRACE))
    probe = ("2001:4860:4860::8888", 53)
    assert {(a.host, a.port) for a in run.external()} == {
        probe,
        ("192.0.2.1", 443),
        ("192.0.2.53", 53),
    }
    allowed = run.external(allow=lambda a: (a.host, a.port) == probe)
    assert probe not in {(a.host, a.port) for a in allowed}
    # İzin yalnızca connect için: aynı adrese veri gönderimi yine sayılır
    data = OfflineRun(0, "", "", parse(TRACE.replace("192.0.2.53", "2001:4860:4860::8888")))
    assert any(a.call == "sendto" for a in data.external(allow=lambda a: a.host.startswith("2001")))
