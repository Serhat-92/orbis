"""Büyük workspace ölçümü (Faz 7 dal 6): süre ve zirve bellek, işlem başına ayrı süreç.

    python scripts/bench/generate.py --size M --out /tmp/orbis-bench/M
    python scripts/bench/run.py --data /tmp/orbis-bench/M --work /tmp/orbis-bench/M-ws \\
        --out results.json

Ağ yok: veri ``generate.py``'nin sentetik dosyalarıdır (198.18.0.0/15); yalnızca içe aktarılır.
Workspace ``--work`` altında sıfırdan kurulur (ORBIS_HOME); kişisel ayarlara dokunulmaz.

Sonuç JSON'u: ortam (Python, işlemci, bellek, orbis sürümü), gözlem sayıları ve her işlem için
``seconds`` ve ``peak_rss_mb``. Kapı değildir; eğilim için (docs/performance.md).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
from generate import nmap_xml  # noqa: E402

NAME = "bench"


def measure(argv: list[str], env: dict[str, str]) -> dict[str, float]:
    """Bir alt süreç: duvar saati süresi ve o sürecin zirve RSS'i (wait4)."""
    start = time.perf_counter()
    # Çıktılar geçici dosyaya: borunun dolup alt sürecin takılması olmaz
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(argv, env=env, stdout=out, stderr=errf)
        _pid, status, usage = os.wait4(proc.pid, 0)
        seconds = time.perf_counter() - start
        out.seek(0)
        errf.seek(0)
        lines = out.read().decode(errors="replace").splitlines()
        err = errf.read().decode(errors="replace")
    # İşlem kendi süresini bildirebilir (ör. TUI: pano içeriğine kadar; kapanış sayılmaz)
    reported = [ln.split()[1] for ln in lines if ln.startswith("SECONDS ")]
    if reported:
        seconds = float(reported[-1])
    code = os.waitstatus_to_exitcode(status)
    if code not in (0, 6):  # 6: workflow onay bekliyor (kullanılmaz)
        raise SystemExit(f"başarısız ({code}): {' '.join(argv)}\n{err[-2000:]}")
    return {"seconds": round(seconds, 2), "peak_rss_mb": round(usage.ru_maxrss / 1024, 1)}


def counts(db: Path) -> dict[str, int]:
    with closing(sqlite3.connect(db)) as c:
        tables = ("observations", "hosts", "services", "endpoints", "technologies", "findings")
        return {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}  # noqa: S608


def environment() -> dict[str, Any]:
    cpu = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
        mem = next(
            int(x.split()[1]) // 1024
            for x in Path("/proc/meminfo").read_text().splitlines()
            if x.startswith("MemTotal")
        )
    except (OSError, StopIteration):
        mem = 0
    rev = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return {
        "python": platform.python_version(),
        "cpu": cpu,
        "cpus": os.cpu_count(),
        "memory_mb": mem,
        "orbis_commit": rev,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--skip-tui", action="store_true")
    args = ap.parse_args()
    manifest = json.loads((args.data / "manifest.json").read_text())
    if args.work.exists():
        shutil.rmtree(args.work)
    env = {
        **os.environ,
        "ORBIS_HOME": str(args.work / "data"),
        "ORBIS_CONFIG_HOME": str(args.work / "config"),
        "ORBIS_LANG": "tr",
        "PYTHONPATH": str(REPO / "src"),
    }
    orbis = [sys.executable, "-m", "orbis"]
    op = [sys.executable, str(HERE / "op.py")]
    results: dict[str, Any] = {"manifest": {k: v for k, v in manifest.items() if k != "files"}}
    results["environment"] = environment()
    ops: dict[str, Any] = {}

    def run(name: str, argv: list[str]) -> None:
        ops[name] = measure(argv, env)
        print(f"{name}: {ops[name]['seconds']} s, {ops[name]['peak_rss_mb']} MB", flush=True)

    measure([*orbis, "init", NAME, "--accept-terms"], env)
    measure(
        [
            *orbis,
            "scope",
            "add",
            "198.18.0.0/15",
            "--tests",
            "active-discovery,active-web",
            "--yes",
        ],
        env,
    )
    imports = []
    for i, f in enumerate(manifest["files"], start=1):
        r = measure([*op, "import", f["tool"], str(args.data / f["file"])], env)
        imports.append({"file": f["file"], **r})
        print(f"import {f['file']}: {r['seconds']} s, {r['peak_rss_mb']} MB", flush=True)
        if i == len(manifest["files"]):
            break
    results["imports"] = imports
    db = args.work / "data" / "workspaces" / NAME / "project.db"
    results["counts"] = counts(db)
    print(results["counts"], flush=True)

    run("findings_list", [*orbis, "--json", "findings", "list"])
    run("assets_list_hosts", [*orbis, "--json", "assets", "list", "--type", "host"])
    run("assets_list_endpoints", [*orbis, "--json", "assets", "list", "--type", "endpoint"])
    nmaps = [i for i, f in enumerate(manifest["files"], start=1) if f["tool"] == "nmap"]
    if len(nmaps) >= 2:
        first, second = f"{nmaps[0]:04d}", f"{nmaps[len(nmaps) // 2]:04d}"
        run("diff", [*orbis, "--json", "diff", first, second])
    run("assets_suggestions", [*orbis, "--json", "assets", "suggestions"])
    run("report_json", [*orbis, "report", "generate", "-f", "json"])
    run("report_html", [*orbis, "report", "generate", "-f", "html"])
    if not args.skip_tui:
        run("tui_open", [*op, "tui-open"])
    # Büyük workspace'e küçük bir tarama (200 host, ~1,4 bin gözlem): artımlı türetme
    small = args.work / "small-nmap.xml"
    import random  # noqa: PLC0415

    small.write_text(nmap_xml(random.Random(1), range(200), 9), encoding="utf-8")  # noqa: S311
    run("small_import", [*op, "import", "nmap", str(small)])
    if (
        "rebuild"
        in subprocess.run(
            [*orbis, "workspace", "--help"], env=env, capture_output=True, text=True, check=False
        ).stdout
    ):
        run("rebuild", [*orbis, "workspace", "rebuild"])
    results["ops"] = ops
    results["db_mb"] = round(db.stat().st_size / 1e6, 1)
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"→ {args.out}")


if __name__ == "__main__":
    main()
