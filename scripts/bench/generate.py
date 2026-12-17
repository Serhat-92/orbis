"""Sentetik büyük workspace girdisi: tohumlu, belirlenimci ham araç çıktıları (Faz 7 dal 6).

    python scripts/bench/generate.py --size L --seed 7 --out /tmp/orbis-bench/L

Yalnızca dosya üretir; ağ kullanmaz. Adresler RFC 2544 kıyaslama ağıdır (198.18.0.0/15) ve
adlar ``bench.example`` altındadır: gerçek bir hedefe karşılık gelmez. Üretilen veri depoya
konmaz (büyük); aynı tohum ve boyut aynı baytları üretir.

Çıktı: ``manifest.json`` ve sırayla içe aktarılacak dosyalar (``0001-nmap.xml``,
``0002-httpx.jsonl``, …). Her dosya tarama başına gözlem sınırının (ADR-013, 100 bin) altında
kalacak biçimde bölünür. Turlar arası bilinçli farklar: bir kısım servisin sürümü değişir, bir
kısım uç nokta kaybolur ya da yeni gelir (diff ve bulgu güncellemesi ölçülsün diye).
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

BASE = int(ipaddress.ip_address("198.18.0.0"))
NET_SIZE = 2**17  # 198.18.0.0/15
PORTS = (
    (22, "ssh", "OpenSSH", "9.6"),
    (80, "http", "nginx", "1.27.5"),
    (443, "https", "nginx", "1.27.5"),
    (8080, "http-proxy", "Apache httpd", "2.4.62"),
    (3306, "mysql", "MySQL", "8.0.36"),
)
# Bir kısmı bulgu kurallarını tetikler (ör. /admin, /.git, /backup)
WORDS = (
    "admin", "backup", "login", "api", "uploads", "assets", "config", ".git", "robots.txt",
    "status", "metrics", "debug", "old", "test", "dev", "static", "images", "docs", "v1", "v2",
)  # fmt: skip
# Gözlem sayısı (bkz. docs/performance.md): nmap host başına ~7, httpx kayıt başına 2
NMAP_HOSTS_PER_FILE = 12_000
HTTPX_RECORDS_PER_FILE = 45_000


@dataclass(frozen=True)
class Size:
    hosts: int
    paths: int  # host başına uç nokta (80/tcp)
    rounds: int


SIZES = {
    "S": Size(hosts=1_000, paths=10, rounds=2),  # ~54 bin gözlem
    "M": Size(hosts=5_000, paths=10, rounds=2),  # ~270 bin gözlem (CI eğilim işi)
    "L": Size(hosts=10_000, paths=10, rounds=4),  # ~1,1 milyon gözlem
}


def ip(i: int) -> str:
    return str(ipaddress.ip_address(BASE + i))


def nmap_xml(rng: random.Random, hosts: range, rnd: int) -> str:
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        '<nmaprun scanner="nmap" args="nmap -sV bench" start="1765000000" version="7.95" '
        'xmloutputversion="1.05">\n',
    ]
    for i in hosts:
        out.append(
            f'<host starttime="{1765000000 + rnd * 86400}" endtime="{1765000100 + rnd * 86400}">'
            f'<status state="up" reason="syn-ack"/><address addr="{ip(i)}" addrtype="ipv4"/>'
            f'<hostnames><hostname name="h{i}.bench.example" type="PTR"/></hostnames><ports>'
        )
        for port, name, product, base_version in PORTS:
            version = base_version
            if rnd and rng.random() < 0.05:  # turlar arası sürüm değişikliği
                version += f".{rnd}"
            out.append(
                f'<port protocol="tcp" portid="{port}"><state state="open" reason="syn-ack"/>'
                f'<service name="{name}" product="{product}" version="{version}" '
                f'method="probed" conf="10"/></port>'
            )
        out.append("</ports></host>\n")
    out.append(
        '<runstats><finished time="1765000200" elapsed="200" exit="success"/>'
        f'<hosts up="{len(hosts)}" down="0" total="{len(hosts)}"/></runstats></nmaprun>\n'
    )
    return "".join(out)


def httpx_records(rng: random.Random, size: Size, rnd: int) -> list[str]:
    lines: list[str] = []
    for i in range(size.hosts):
        for p in range(size.paths):
            if rnd and rng.random() < 0.03:
                continue  # bu turda görülmedi
            word = WORDS[p % len(WORDS)] + ("" if p < len(WORDS) else str(p))
            if rnd and rng.random() < 0.02:
                word += f"-r{rnd}"  # yeni uç nokta
            status = 403 if word.startswith(("backup", ".git", "config")) else 200
            rec = {
                "timestamp": f"2026-12-{10 + rnd:02d}T00:00:00Z",
                "url": f"http://{ip(i)}:80/{word}",
                "input": f"http://{ip(i)}:80/{word}",
                "host": ip(i),
                "port": "80",
                "scheme": "http",
                "status_code": status,
                "content_length": 900 + rng.randrange(200),
                "title": f"App {i % 97} {word}",
                "webserver": "nginx/1.27.5",
                "tech": ["Nginx:1.27.5"],
                "content_type": "text/html",
                "failed": False,
            }
            lines.append(json.dumps(rec, sort_keys=True))
    return lines


def generate(size_name: str, seed: int, out: Path) -> dict[str, object]:
    size = SIZES[size_name]
    rng = random.Random(seed)  # noqa: S311 — kriptografik değil; belirlenimci sentetik veri
    out.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, str]] = []
    n = 0

    def write(tool: str, ext: str, text: str) -> None:
        nonlocal n
        n += 1
        name = f"{n:04d}-{tool}{ext}"
        (out / name).write_text(text, encoding="utf-8")
        files.append({"tool": tool, "file": name})

    for rnd in range(size.rounds):
        for start in range(0, size.hosts, NMAP_HOSTS_PER_FILE):
            hosts = range(start, min(size.hosts, start + NMAP_HOSTS_PER_FILE))
            write("nmap", ".xml", nmap_xml(rng, hosts, rnd))
        lines = httpx_records(rng, size, rnd)
        for start in range(0, len(lines), HTTPX_RECORDS_PER_FILE):
            write(
                "httpx", ".jsonl", "\n".join(lines[start : start + HTTPX_RECORDS_PER_FILE]) + "\n"
            )
    manifest = {"size": size_name, "seed": seed, **asdict(size), "files": files}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", choices=sorted(SIZES), default="S")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    m = generate(args.size, args.seed, args.out)
    print(f"{len(m['files'])} dosya → {args.out}")  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
