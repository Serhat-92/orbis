"""Deneme 4: build()'i ayrı bir süreçte, JSON-RPC 2.0 (satır başına bir mesaj) ile çağırmak.

Ölçülen: (a) süreç içi build(), (b) her çağrıda yeni süreç, (c) kalıcı süreçte çağrı başına
gecikme. Plugin olarak şablonun örnek adaptörü (templates/plugin) kullanılır. Ağ yok.
"""

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SERVER = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from orbis.sdk import ScanRequest
from orbis_mytool.adapter import MytoolAdapter
adapter = MytoolAdapter()
for line in sys.stdin:
    msg = json.loads(line)
    p = msg["params"]
    spec = adapter.build(ScanRequest(tuple(p["targets"]), p["profile"]), Path(p["workdir"]))
    out = {"jsonrpc": "2.0", "id": msg["id"], "result": {"argv": list(spec.argv), "risk": spec.risk.value}}
    sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
"""
SRC = str(REPO / "templates" / "plugin" / "src")
REQ = {"targets": ["http://192.0.2.10:8080/"], "profile": "standard", "workdir": "/ws/s1"}


def in_process(n: int) -> float:
    sys.path.insert(0, SRC)
    from orbis_mytool.adapter import MytoolAdapter

    from orbis.sdk import ScanRequest

    a = MytoolAdapter()
    t = time.perf_counter()
    for _ in range(n):
        a.build(ScanRequest(tuple(REQ["targets"]), "standard"), Path("/ws/s1"))
    return (time.perf_counter() - t) / n * 1000


def rpc(proc: subprocess.Popen, i: int) -> dict:
    proc.stdin.write(
        json.dumps({"jsonrpc": "2.0", "id": i, "method": "build", "params": REQ}) + "\n"
    )
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())


def spawn_each(n: int) -> float:
    times = []
    for i in range(n):
        t = time.perf_counter()
        p = subprocess.Popen(
            [sys.executable, "-c", SERVER, SRC],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        rpc(p, i)
        p.stdin.close()
        p.wait()
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def persistent(n: int) -> float:
    p = subprocess.Popen(
        [sys.executable, "-c", SERVER, SRC],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    rpc(p, 0)  # ısınma
    t = time.perf_counter()
    for i in range(1, n + 1):
        assert rpc(p, i)["result"]["argv"][0] == "mytool"
    elapsed = (time.perf_counter() - t) / n * 1000
    p.stdin.close()
    p.wait()
    return elapsed


print(f"süreç içi build():          {in_process(2000):.3f} ms/çağrı")
print(f"her çağrıda yeni süreç:     {spawn_each(10):.1f} ms/çağrı (medyan)")
print(f"kalıcı süreç, JSON-RPC:     {persistent(2000):.3f} ms/çağrı")
