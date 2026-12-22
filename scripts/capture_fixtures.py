"""Parser fixture'larını lab ortamındaki GERÇEK araç çıktılarından üretir (spec 17.2).

    lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
    ORBIS_LAB_URL=http://127.0.0.1:18080/ python scripts/capture_fixtures.py

- Araçlar platformun kendisiyle çalıştırılır: kapsam yalnızca lab adres:port'ları (127.0.0.1:
  18080, 12222, 18443; 127.0.0.2: 18443, 18444); lab dışındaki her hedef platform tarafından
  reddedilir. Yalnızca bir yakalama: ``python scripts/capture_fixtures.py httpx/l3``.
- Her fixture'ın yanına ``<ad>.meta.yaml`` yazılır: araç, sürüm, komut satırı, varyant.
- IP ve adlar belgeleme değerleriyle değiştirilir (127.0.0.1 → 192.0.2.10, 127.0.0.2 →
  192.0.2.11, localhost → lab.example.com); mutlak yollar kaldırılır.
- Varyantlar: ``normal`` (gerçek), ``empty`` (gerçek; sonuç üretmeyen çalıştırma),
  ``partial`` (normal çıktının deterministik olarak kesilmiş hali).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import ScanState, TestType
from orbis.core.models.ids import utcnow
from orbis.scope.rules import RuleAction, RuleKind

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab"
FIXTURES = ROOT / "tests" / "fixtures"
LAB_HOST = "127.0.0.1"
LAB_HOST2 = "127.0.0.2"  # yalnızca korelasyon Seviye 3 ("iki host, aynı uygulama")
LAB_URL = f"http://{LAB_HOST}:18080/"
LAB_SSH = f"http://{LAB_HOST}:12222/"
LAB_PORTS = "18080,12222,18443,18444"
# Korelasyon Seviye 3: uygulama A iki hostta (aynı sertifika/içerik/favicon), uygulama B farklı;
# 18080'in favicon'u yok (404: favicon sinyali sayılmamalı)
LAB_L3 = (
    LAB_URL,
    f"https://{LAB_HOST}:18443/",
    f"https://{LAB_HOST2}:18443/",
    f"https://{LAB_HOST2}:18444/",
)
LAB_DNS = os.environ.get("ORBIS_LAB_DNS", "127.0.0.1:15353")  # lab CoreDNS (sistem çözücüsü değil)

_PRIVATE = re.compile(
    r"\b(?:172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b"
)


@dataclass(frozen=True)
class Capture:
    tool: str
    name: str
    target: str | tuple[str, ...]
    options: dict[str, object]
    raw_args: tuple[str, ...] = ()
    variant: str = "normal"
    profile: str = "standard"
    derive_partial: bool = True


CAPTURES = [
    Capture("nmap", "lab_services", LAB_HOST, {"ports": LAB_PORTS}),
    # deep profili: --script "default and not (external or broadcast)" (NSE betik çıktısı)
    Capture(
        "nmap", "lab_deep", LAB_HOST, {"ports": LAB_PORTS}, profile="deep", derive_partial=False
    ),
    Capture("ffuf", "basic", LAB_URL, {"wordlist": str(LAB / "wordlist-small.txt")}),
    Capture(
        "ffuf", "empty", LAB_URL, {"wordlist": str(LAB / "wordlist-miss.txt")}, variant="empty"
    ),
    Capture("gobuster", "basic", LAB_URL, {"wordlist": str(LAB / "wordlist-small.txt")}),
    Capture(
        "gobuster", "empty", LAB_URL, {"wordlist": str(LAB / "wordlist-miss.txt")}, variant="empty"
    ),
    Capture("whatweb", "basic", LAB_URL, {}),
    Capture("whatweb", "empty", LAB_SSH, {}, variant="empty"),  # HTTP olmayan lab portu
    Capture("httpx", "basic", LAB_URL, {}),
    Capture("httpx", "empty", LAB_URL, {}, raw_args=("-mc", "599"), variant="empty"),
    Capture("httpx", "l3", LAB_L3, {"favicon": True}, derive_partial=False),
    # DNSx: yalnızca lab CoreDNS'e sorar (forward yok). 198.51.100.x yalnızca DNS yanıtında yer alır.
    Capture(
        "dnsx",
        "basic",
        (
            "web.lab.example",
            "ssh.lab.example",
            "ext.lab.example",
            "alias.lab.example",
            "saas.lab.example",
            "v6.lab.example",
            "missing.lab.example",
        ),
        {"resolver": LAB_DNS},
    ),
    Capture(
        "dnsx",
        "wildcard",
        ("a.wild.lab.example", "b.wild.lab.example", "web.lab.example"),
        {"resolver": LAB_DNS},
        derive_partial=False,
    ),
    Capture(
        "dnsx",
        "nxdomain",
        ("missing.lab.example",),
        {"resolver": LAB_DNS},
        variant="nxdomain",
        derive_partial=False,
    ),
    # Lab zonu dışındaki ad: CoreDNS REFUSED döner (özyineleme yok) → boş çıktı
    Capture("dnsx", "empty", ("x.refused.example",), {"resolver": LAB_DNS}, variant="empty"),
]

EXT = {
    "nmap": ".xml",
    "ffuf": ".json",
    "whatweb": ".json",
    "httpx": ".jsonl",
    "gobuster": ".txt",
    "dnsx": ".jsonl",
}


def sanitize(text: str, workspace: Path) -> str:
    text = text.replace(str(workspace.resolve()), "WORKSPACE").replace(str(workspace), "WORKSPACE")
    text = text.replace(str(ROOT), "REPO").replace(str(Path.home()), "HOME")
    text = re.sub(r"/tmp/[^\s\"'<>]*?/raw\.(xml|json|jsonl|txt)", r"raw.\1", text)
    text = text.replace(LAB_HOST, "192.0.2.10").replace(LAB_HOST2, "192.0.2.11")
    text = text.replace("localhost", "lab.example.com")
    return _PRIVATE.sub("192.0.2.20", text)


def truncate(text: str) -> str:
    """Normal çıktının ~%60'ında, bir kaydın ortasında kesilmiş hali."""
    cut = int(len(text) * 0.6)
    return text[:cut]


async def capture(app: Application, c: Capture) -> None:
    prepared = await app.scans.prepare(
        c.tool,
        ScanRequest(
            targets=(c.target,) if isinstance(c.target, str) else c.target,
            profile=c.profile,
            options=c.options,
            raw_args=c.raw_args,
        ),
    )
    if not prepared.allowed:
        raise SystemExit(f"{c.tool}/{c.name}: kapsam reddi: {prepared.rejection}")
    outcome = await app.scans.execute(prepared, approved_via="--yes")
    if outcome.state is not ScanState.COMPLETED:
        raise SystemExit(f"{c.tool}/{c.name}: {outcome.state}")
    raw = next(p for p in outcome.workdir.iterdir() if p.name.startswith("raw."))
    text = raw.read_text(encoding="utf-8", errors="replace")
    version = prepared.tool_version or "unknown"
    major_minor = ".".join(version.split(".")[:2])
    outdir = FIXTURES / c.tool / major_minor
    outdir.mkdir(parents=True, exist_ok=True)
    argv = [sanitize(a, app.layout.root) for a in prepared.spec.argv]

    def write(name: str, content: str, variant: str, note: str = "") -> None:
        path = outdir / f"{name}{EXT[c.tool]}"
        path.write_text(sanitize(content, app.layout.root), encoding="utf-8")
        meta = {
            "tool": c.tool,
            "tool_version": version,
            "variant": variant,
            "source": "lab (lab/docker-compose.yml)",
            "argv": argv,
            "captured_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sanitized": (
                "127.0.0.1→192.0.2.10, 127.0.0.2→192.0.2.11, localhost→lab.example.com, "
                "mutlak yollar kaldırıldı"
            ),
        }
        if note:
            meta["note"] = note
        (outdir / f"{name}.meta.yaml").write_text(
            yaml.safe_dump(meta, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
        print(f"  {path.relative_to(ROOT)} ({variant}, {len(content)} bayt)")

    write(c.name, text, c.variant)
    if c.variant == "normal" and c.derive_partial:  # kısmi varyant normal çıktıdan türetilir
        write(
            "truncated" if c.tool != "nmap" else "lab_services_truncated",
            truncate(text),
            "partial",
            note=f"{c.name}{EXT[c.tool]} dosyasının ilk %60'ı (yarıda kalan çalıştırma)",
        )


async def main() -> None:
    if os.environ.get("ORBIS_LAB_URL", "").rstrip("/") != LAB_URL.rstrip("/"):
        raise SystemExit(f"ORBIS_LAB_URL={LAB_URL} olmalı (lab ortamı çalışıyor olmalı).")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ORBIS_HOME"] = f"{tmp}/data"
        os.environ["ORBIS_CONFIG_HOME"] = f"{tmp}/config"
        app = Application(resolver=None)
        app.workspaces.init("fixtures")
        app.scope.add_rule(
            app.scope.build_rule(
                LAB_HOST, RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
            )
        )
        app.scope.add_rule(
            app.scope.build_rule(LAB_HOST2, RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
        )
        app.scope.add_rule(app.scope.build_rule(LAB_PORTS, RuleAction.INCLUDE, kind=RuleKind.PORT))
        # DNSx adları (DNS sorgusu yalnızca lab çözücüsüne gider)
        for name in ("*.lab.example", "*.refused.example"):
            app.scope.add_rule(
                app.scope.build_rule(name, RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
            )
        only = set(sys.argv[1:])
        for c in CAPTURES:
            if only and c.tool not in only and f"{c.tool}/{c.name}" not in only:
                continue
            print(f"{c.tool}/{c.name}")
            await capture(app, c)
        app.close()
        if not only or "nmap" in only:
            await capture_nmap_empty()


def lab_container_ip() -> str:
    """lab-web-static konteynerinin Docker ağı IP'si (lab'ın kendisi)."""
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("docker bulunamadı")
    out = subprocess.run(  # noqa: S603
        [docker, "inspect", "--format", "{{json .NetworkSettings.Networks}}", "lab-web-static-1"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    nets = json.loads(out)
    edge = next((v for k, v in nets.items() if k.endswith("_edge")), None)
    if not edge or not edge.get("IPAddress"):
        raise SystemExit("lab-web-static-1 edge ağı IP'si bulunamadı")
    return str(edge["IPAddress"])


async def capture_nmap_empty() -> None:
    """Boş sonuç: lab web konteynerinde kapalı portlar (1-10). Ayrı workspace ve kapsam."""
    ip = lab_container_ip()
    app = Application(resolver=None)
    app.workspaces.init("fixtures-empty")
    app.scope.add_rule(app.scope.build_rule(ip, RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,)))
    app.scope.add_rule(app.scope.build_rule("1-10", RuleAction.INCLUDE, kind=RuleKind.PORT))
    print(f"nmap/no_open_ports (lab-web-static {ip})")
    await capture(app, Capture("nmap", "no_open_ports", ip, {"ports": "1-10"}, variant="empty"))
    app.close()


if __name__ == "__main__":
    asyncio.run(main())
