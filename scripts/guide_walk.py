"""Belge yürüyüşü (Faz 6 plugin rehberi; Faz 7 dal 8: tüm çekirdek belgeler).

Temiz bir sanal ortama **yalnızca orbis wheel'i** kurar ve verilen belgelerdeki
``<!-- guide-walk -->`` işaretli komut bloklarını sırayla, tek bir bash oturumunda çalıştırır.
orbis kaynak ağacı içe aktarılamaz (çalışma dizini geçici, ``PYTHONPATH`` yok); yalnızca şablon
dizini ``ORBIS_TEMPLATE`` ile verilir. Bir adım başarısız olursa çıkış kodu 1.

Lab güvencesi (``walk_blocks`` denetler): işaretli bloklardaki ``orbis`` komutlarında 127.0.0.1
dışında hedef, URL ya da IPv4 adresi olamaz.

Dil eşliği: bir belgenin Türkçe ve İngilizce sürümleri aynı komut bloklarını taşır (yorumlar
hariç); eşler ``PAIRS`` listesinde, denetim birim testinde (``same_commands``).

    uv build --wheel -o dist
    python scripts/guide_walk.py --wheel dist/orbis_recon-*.whl
    python scripts/guide_walk.py --wheel dist/orbis_recon-*.whl --lang en --doc docs/en/...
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
LAB_TARGET = re.compile(r"(https?://)?127\.0\.0\.1(:\d+)?(/\S*)?")
# Bir ``orbis`` komut satırında hedef sayılanlar: tarama alt komutlarının konumsal hedefi,
# ``-i target=...`` girdisi, her URL ve her IPv4 biçimli değer.
SCAN = re.compile(r"\borbis scan (?:run \S+|services|web) ([^\s-]\S*)")
TARGET_INPUT = re.compile(r"\btarget=(\S+)")
URL = re.compile(r"\bhttps?://\S+")
IPV4 = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])")
ORBIS_LINE = re.compile(r"^\s*(?:\w+=\S*\s+)*orbis\s", re.M)
COMMENT = re.compile(r"(?:^|\s)#.*$")
# Aynı komutları taşıması gereken (Türkçe, İngilizce) belge eşleri; dal 8 PR'ları ekler.
PAIRS: list[tuple[str, str]] = [
    ("docs/quickstart.md", "docs/en/quickstart.md"),
    ("docs/plugin-guide/01-baslangic.md", "docs/en/plugin-guide/01-getting-started.md"),
]
# Ağ/kimlik bilgisi için gerekenler dışında ortam taşınmaz.
PASS_ENV = ("http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
# Araç yolları (ör. CI'daki ORBIS_TOOLS_FFUF_EXECUTABLE); sır değil, yalnızca yol.
PASS_ENV_PATTERN = re.compile(r"ORBIS_TOOLS_[A-Z0-9_]+_EXECUTABLE")


def walk_blocks(markdown: str) -> list[str]:
    """``<!-- guide-walk -->`` satırından hemen sonra gelen ```bash bloklarının içeriği."""
    blocks = []
    for part in markdown.split(MARKER)[1:]:
        match = FENCE.match(part.lstrip("\n"))
        if match is None:
            raise ValueError("guide-walk işaretinden sonra ```bash bloğu yok")
        blocks.append(match.group(1))
    for block in blocks:
        for target in lab_violations(block):
            raise ValueError(f"rehber yürüyüşünde lab dışı tarama hedefi: {target}")
    return blocks


def lab_violations(block: str) -> list[str]:
    """Bloğun ``orbis`` satırlarında 127.0.0.1 olmayan hedef, URL ya da IPv4 değerleri."""
    bad: list[str] = []
    for raw in block.splitlines():
        if not ORBIS_LINE.match(raw):
            continue
        line = COMMENT.sub("", raw)
        found = SCAN.findall(line) + TARGET_INPUT.findall(line) + URL.findall(line)
        found += [ip for ip in IPV4.findall(line) if ip != "127.0.0.1"]
        bad += [t for t in found if not LAB_TARGET.fullmatch(t.strip("\"'"))]
    return bad


def commands(markdown: str) -> list[list[str]]:
    """İşaretli blokların komutları: yorumlar ve boş satırlar atılır, boşluk sadeleşir."""
    out = []
    for block in walk_blocks(markdown):
        lines = (" ".join(COMMENT.sub("", line).split()) for line in block.splitlines())
        out.append([line for line in lines if line])
    return out


def same_commands(tr_markdown: str, en_markdown: str) -> list[str]:
    """İki dil sürümü arasındaki komut farkları (boş liste: eşit)."""
    tr, en = commands(tr_markdown), commands(en_markdown)
    if len(tr) != len(en):
        return [f"blok sayısı farklı: tr {len(tr)}, en {len(en)}"]
    return [
        f"blok {i}: tr {a!r} / en {b!r}"
        for i, (a, b) in enumerate(zip(tr, en, strict=True), 1)
        if a != b
    ]


def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, **kwargs)  # type: ignore[call-overload]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wheel", required=True, help="orbis wheel'i (glob kabul edilir)")
    ap.add_argument(
        "--doc",
        action="append",
        type=Path,
        help="yürünecek belge (birden çok verilebilir, sırayla; varsayılan plugin rehberi 01)",
    )
    ap.add_argument("--lang", choices=("tr", "en"), default="tr", help="ORBIS_LANG (varsayılan tr)")
    ap.add_argument(
        "--in-repo",
        action="store_true",
        help="blokları depo kökünde çalıştır (ör. lab/wordlist-small.txt); orbis yine wheel'den",
    )
    ap.add_argument("--keep", action="store_true", help="geçici dizini silme")
    args = ap.parse_args()
    wheels = sorted(glob.glob(args.wheel))
    if len(wheels) != 1:
        print(f"tek bir wheel bekleniyordu: {wheels}", file=sys.stderr)
        return 2
    docs = args.doc or [GUIDE]
    blocks = [b for doc in docs for b in walk_blocks(doc.read_text(encoding="utf-8"))]
    if not blocks:
        print(f"işaretli blok yok: {[str(d) for d in docs]}", file=sys.stderr)
        return 2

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
        env = {
            k: v for k, v in os.environ.items() if k in PASS_ENV or PASS_ENV_PATTERN.fullmatch(k)
        }
        env |= {
            "PATH": f"{venv / 'bin'}:/usr/local/bin:/usr/bin:/bin",
            "HOME": str(home),
            "ORBIS_HOME": str(home / "data"),
            "ORBIS_CONFIG_HOME": str(home / "config"),
            "ORBIS_TEMPLATE": str(TEMPLATE),
            "ORBIS_LANG": args.lang,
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
            run(["bash", str(tmp / "walk.sh")], cwd=REPO if args.in_repo else work, env=env)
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
