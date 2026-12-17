"""Ağsız çalıştırma ve dış bağlantı denemesi yakalama (test yardımcısı; src'ye girmez).

Bir aracı **boş bir ağ ad alanında** (``unshare -rn``: yalnızca loopback) çalıştırır; isteğe
bağlı olarak aynı ad alanında yerel bir HTTP sunucusu açar. Süreç ağacının her ``connect``,
``sendto``, ``sendmsg``, bağlı soket ``write``'ı (ve ``close``) çağrısı ``strace -f`` ile kaydedilir. Böylece:

- Dışarıya **hiçbir paket gidemez** (ad alanında yalnızca ``lo`` vardır), ve
- dış bir adrese yapılan **her deneme görülür** (başarısız olsa bile).

Loopback dışındaki her deneme ``external`` listesine girer; testler bunun boş olmasını ister.
Bilinen ve kaçınılmaz bir deneme yalnızca açıkça izin verilirse (``allow``) ve o sokete hiç
veri gönderilmemişse kabul edilir.
"""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

ADDR = re.compile(
    r"sa_family=AF_INET6?, sin6?_port=htons\((?P<port>\d+)\), "
    r"(?:sin_addr=inet_addr\(\"(?P<v4>[^\"]+)\"\)"
    r"|sin6_flowinfo=[^,]+, inet_pton\(AF_INET6, \"(?P<v6>[^\"]+)\")"
)
LINE = re.compile(r"^(?P<pid>\d+)\s+(?P<call>connect|sendto|sendmsg|write|close)\((?P<fd>\d+)")
# Başarısız connect soketi bağlamaz (fd kapatılıp yeniden kullanılabilir)
FAILED = re.compile(r"= -1 (?!EINPROGRESS)")


# Lab hedefleri: açıkça ve yalnızca bu adres:port'lar (lab/docker-compose.yml). 127.0.0.0/8'in
# tamamı serbest DEĞİL: başka bir loopback adresi ya da port dış deneme sayılır.
LAB_ENDPOINTS = frozenset(
    {
        ("127.0.0.1", 18080),  # web-static (HTTP)
        ("127.0.0.1", 12222),  # ssh
        ("127.0.0.1", 15353),  # CoreDNS
        ("127.0.0.1", 18443),  # uygulama A (TLS)
        ("127.0.0.2", 18443),  # uygulama A, ikinci host (korelasyon Seviye 3)
        ("127.0.0.2", 18444),  # uygulama B (TLS, negatif örnek)
    }
)


@dataclass(frozen=True)
class Attempt:
    pid: int
    call: str  # connect | sendto | sendmsg | write
    fd: int
    host: str
    port: int
    line: str

    @property
    def lab(self) -> bool:
        """Bildirilen lab adres:port'larından biri mi? (yalnızca bunlar iç sayılır)"""
        return (str(ipaddress.ip_address(self.host)), self.port) in LAB_ENDPOINTS

    @property
    def sends_data(self) -> bool:
        return self.call != "connect"


@dataclass
class OfflineRun:
    returncode: int
    stdout: str
    stderr: str
    attempts: list[Attempt] = field(default_factory=list)

    def external(self, allow: Callable[[Attempt], bool] = lambda a: False) -> list[Attempt]:
        """Dış denemeler. İzin verilen bir bağlantının soketine veri gönderilirse o da
        sayılır (izin yalnızca veri göndermeyen ``connect`` içindir)."""
        out = []
        for a in self.attempts:
            if a.lab:
                continue
            if allow(a) and not a.sends_data:
                continue
            out.append(a)
        return out


def unavailable() -> str | None:
    """Ağsız çalıştırma bu makinede mümkün değilse nedeni."""
    for tool in ("unshare", "strace", "ip"):
        if shutil.which(tool) is None:
            return f"{tool} yok"
    probe = subprocess.run(["unshare", "-rn", "true"], capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        return f"unshare -rn çalışmıyor: {probe.stderr.strip()}"
    return None


def parse(trace: str) -> list[Attempt]:
    """strace çıktısı → denemeler. ``write``/adressiz ``sendto`` bağlı soketin adresine sayılır."""
    by_fd: dict[tuple[int, int], tuple[str, int]] = {}
    out: list[Attempt] = []
    for raw in trace.splitlines():
        m = LINE.match(raw)
        if m is None:
            continue
        pid, call, fd = int(m["pid"]), m["call"], int(m["fd"])
        if call == "close":
            by_fd.pop((pid, fd), None)
            continue
        addr = ADDR.search(raw)
        if addr is not None:
            host = addr["v4"] or addr["v6"]
            target = (host, int(addr["port"]))
            if call == "connect" and not FAILED.search(raw):
                by_fd[(pid, fd)] = target
        elif (pid, fd) in by_fd and call != "connect":
            target = by_fd[(pid, fd)]
        else:
            continue  # AF_UNIX, dosya yazımı vb.
        out.append(Attempt(pid, call, fd, target[0], target[1], raw.strip()[:240]))
    return out


SCRIPT = """
set -e
ip link set lo up
if [ -n "$NETGUARD_SERVE" ]; then
  (cd "$NETGUARD_SERVE" && exec python3 -m http.server "$NETGUARD_PORT" --bind 127.0.0.1 \
     </dev/null >/dev/null 2>&1) &
  python3 - <<'PY'
import os, socket, time
for _ in range(100):
    try:
        socket.create_connection(("127.0.0.1", int(os.environ["NETGUARD_PORT"])), 0.2).close()
        break
    except OSError:
        time.sleep(0.05)
PY
fi
status=0
strace -f -qq -e trace=connect,sendto,sendmsg,write,close -e signal=none -o "$NETGUARD_TRACE" \
  -- "$@" </dev/null || status=$?
kill $(jobs -p) 2>/dev/null || true
exit $status
"""


def run_offline(
    argv: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str] | None = None,
    serve: Path | None = None,
    port: int = 18080,
    timeout: int = 120,
) -> OfflineRun:
    with tempfile.TemporaryDirectory(prefix="netguard-") as tmp:
        trace = Path(tmp) / "trace.txt"
        full_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), **(env or {})}
        full_env |= {
            "NETGUARD_TRACE": str(trace),
            "NETGUARD_SERVE": str(serve) if serve else "",
            "NETGUARD_PORT": str(port),
        }
        proc = subprocess.run(
            ["unshare", "-rn", "sh", "-c", SCRIPT, "netguard", *argv],
            cwd=cwd,
            env=full_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        text = trace.read_text(encoding="utf-8", errors="replace") if trace.exists() else ""
    return OfflineRun(proc.returncode, proc.stdout, proc.stderr, parse(text))
