"""Plugin rehberi yürüyüşü (Faz 6, 16.3: "çekirdeğe dokunmadan yeni adaptör").

Temiz bir sanal ortama **yalnızca orbis wheel'i** kurar ve ``docs/plugin-guide/01-baslangic.md``
içindeki ``<!-- guide-walk -->`` işaretli komut bloklarını sırayla, tek bir bash oturumunda
çalıştırır. orbis kaynak ağacı içe aktarılamaz (çalışma dizini geçici, ``PYTHONPATH`` yok);
yalnızca şablon dizini ``ORBIS_TEMPLATE`` ile verilir. Bir adım başarısız olursa çıkış kodu 1.

Tarama adımı şablondaki sahte aracı kullanır; ağa çıkmaz. Bloklarda 127.0.0.1 dışında bir
tarama hedefi olamaz (``walk_blocks`` denetler).

    uv build --wheel -o dist
    python scripts/guide_walk.py --wheel dist/orbis_recon-*.whl
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUIDE = REPO / "docs" / "plugin-guide" / "01-baslangic.md"
TEMPLATE = REPO / "templates" / "plugin"
MARKER = "<!-- guide-walk -->"
FENCE = re.compile(r"```bash\n(.*?)```", re.DOTALL)
SCAN = re.compile(r"orbis scan run \S+ (\S+)")
LAB_TARGET = re.compile(r"(https?://)?127\.0\.0\.1(:\d+)?(/\S*)?")
# Ağ/kimlik bilgisi için gerekenler dışında ortam taşınmaz.
PASS_ENV = ("http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")


def walk_blocks(markdown: str) -> list[str]:
    """``<!-- guide-walk -->`` satırından hemen sonra gelen ```bash bloklarının içeriği."""
    blocks = []
    for part in markdown.split(MARKER)[1:]:
        match = FENCE.match(part.lstrip("\n"))
        if match is None:
            raise ValueError("guide-walk işaretinden sonra ```bash bloğu yok")
        blocks.append(match.group(1))
    for block in blocks:
        for target in SCAN.findall(block):
            if not LAB_TARGET.fullmatch(target):
                raise ValueError(f"rehber yürüyüşünde lab dışı tarama hedefi: {target}")
    return blocks


def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, **kwargs)  # type: ignore[call-overload]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wheel", required=True, help="orbis wheel'i (glob kabul edilir)")
    ap.add_argument("--keep", action="store_true", help="geçici dizini silme")
    args = ap.parse_args()
    wheels = sorted(glob.glob(args.wheel))
    if len(wheels) != 1:
        print(f"tek bir wheel bekleniyordu: {wheels}", file=sys.stderr)
        return 2
    blocks = walk_blocks(GUIDE.read_text(encoding="utf-8"))

    tmp = Path(tempfile.mkdtemp(prefix="orbis-guide-walk-"))
    try:
        venv = tmp / "venv"
        run([sys.executable, "-m", "venv", str(venv)])
        py = venv / "bin" / "python"
        run([str(py), "-m", "pip", "install", "-q", "--upgrade", "pip"])
        run([str(py), "-m", "pip", "install", "-q", wheels[0]])

        work = tmp / "work"
        home = tmp / "home"
        work.mkdir()
        home.mkdir()
        env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
        env |= {
            "PATH": f"{venv / 'bin'}:/usr/local/bin:/usr/bin:/bin",
            "HOME": str(home),
            "ORBIS_HOME": str(home / "data"),
            "ORBIS_CONFIG_HOME": str(home / "config"),
            "ORBIS_TEMPLATE": str(TEMPLATE),
            "ORBIS_LANG": "tr",
            "NO_COLOR": "1",
            "LANG": "C.UTF-8",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
        # orbis kaynak ağacı değil, kurulu wheel kullanılıyor mu?
        where = run(
            [str(py), "-c", "import orbis; print(orbis.__file__)"],
            cwd=work,
            env=env,
            capture_output=True,
        ).stdout.strip()
        if not where.startswith(str(venv)) or where.startswith(str(REPO)):
            print(f"orbis kurulu wheel'den gelmiyor: {where}", file=sys.stderr)
            return 1
        print(f"orbis: {where}")

        script = ["set -euo pipefail"]
        for i, block in enumerate(blocks, 1):
            script.append(f"echo '::group::rehber bloğu {i}/{len(blocks)}'")
            script.append(block.rstrip())
            script.append("echo '::endgroup::'")
        (tmp / "walk.sh").write_text("\n".join(script) + "\n", encoding="utf-8")
        try:
            run(["bash", str(tmp / "walk.sh")], cwd=work, env=env)
        except subprocess.CalledProcessError as exc:
            print(f"rehber yürüyüşü başarısız (çıkış {exc.returncode})", file=sys.stderr)
            return 1
        print(f"rehber yürüyüşü geçti: {len(blocks)} blok")
        return 0
    finally:
        if args.keep:
            print(f"geçici dizin: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
