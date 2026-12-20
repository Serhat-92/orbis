"""Yayın sonrası doğrulama (Faz 7 dal 7).

``release.yml``'in yayın sonrası işi bunu kullanır:

``files``
    Dizindeki (TestPyPI ya da PyPI) her dosya, derlenen artefaktla aynı mı (sha256)? Dosya
    indirilir, özeti yeniden hesaplanır; ardından Integrity API'den provenance alınır ve
    ``pypi-attestations verify pypi --provenance-file`` ile, beklenen depoya
    (``https://github.com/Serhat-92/orbis``) karşı doğrulanır. Provenance yoksa (404) hata.

``requirements``
    Kurulu ``orbis-recon``'un çalışma bağımlılıkları (extra'lar hariç). TestPyPI'den
    ``--no-deps`` ile kurulan paketin bağımlılıkları **yalnızca** gerçek PyPI'den kurulsun diye:
    iki dizin hiçbir zaman ``--extra-index-url`` ile karıştırılmaz (bağımlılık karışıklığı).

    python scripts/release_verify.py files --index testpypi --version 1.0.0rc1 --dist dist/
    python scripts/release_verify.py requirements > reqs.txt

Yalnızca standart kütüphane; ağ yalnızca PyPI/TestPyPI'ye.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from importlib import metadata
from pathlib import Path

PROJECT = "orbis-recon"
REPOSITORY = "https://github.com/Serhat-92/orbis"
HOSTS = {"testpypi": "https://test.pypi.org", "pypi": "https://pypi.org"}
INTEGRITY_ACCEPT = "application/vnd.pypi.integrity.v1+json"
USER_AGENT = "orbis-release-verify"


def release_url(index: str, version: str) -> str:
    return f"{HOSTS[index]}/pypi/{PROJECT}/{version}/json"


def provenance_url(index: str, version: str, filename: str) -> str:
    return f"{HOSTS[index]}/integrity/{PROJECT}/{version}/{filename}/provenance"


def runtime_requirements(requires: list[str] | None) -> list[str]:
    """``Requires-Dist`` satırlarından extra'ya bağlı olmayanlar (ortam işaretleri korunur)."""
    out = []
    for req in requires or []:
        marker = req.split(";", 1)[1] if ";" in req else ""
        if "extra" in marker:
            continue
        out.append(req.strip())
    return out


def _get(url: str, accept: str = "application/json") -> bytes:
    # Yalnızca iki dizinin https adresleri (ve dizinin verdiği dosya adresleri); file: vb. yok.
    if not url.startswith(
        (
            "https://pypi.org/",
            "https://test.pypi.org/",
            "https://files.pythonhosted.org/",
            "https://test-files.pythonhosted.org/",
        )
    ):
        raise ValueError(f"beklenmeyen adres: {url}")
    # S310: adres yukarıda https ve sabit alan adlarıyla sınırlandı.
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return bytes(response.read())


def _release(index: str, version: str, wait_s: int) -> dict[str, object]:
    """Sürüm sayfası; yeni yüklenen sürüm dizinde birkaç dakika gecikebilir."""
    deadline = time.monotonic() + wait_s
    while True:
        try:
            return dict(json.loads(_get(release_url(index, version))))
        except urllib.error.HTTPError as exc:
            if exc.code != 404 or time.monotonic() > deadline:
                raise
            time.sleep(15)


def verify_files(index: str, version: str, dist: Path, wait_s: int) -> list[str]:
    errors: list[str] = []
    local = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dist.iterdir())}
    if not local:
        return [f"{dist} boş"]
    remote = {
        f["filename"]: (f["url"], f["digests"]["sha256"])
        for f in _release(index, version, wait_s)["urls"]  # type: ignore[union-attr]
    }
    for name, digest in local.items():
        if name not in remote:
            errors.append(f"{name} dizinde yok")
            continue
        url, remote_digest = remote[name]
        if remote_digest != digest:
            errors.append(f"{name}: dizindeki özet {remote_digest}, derlenen {digest}")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(_get(url, "*/*"))
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                errors.append(f"{name}: indirilen dosyanın özeti farklı")
                continue
            try:
                prov = _get(provenance_url(index, version, name), INTEGRITY_ACCEPT)
            except urllib.error.HTTPError as exc:
                errors.append(f"{name}: provenance alınamadı (HTTP {exc.code})")
                continue
            prov_path = Path(tmp) / "provenance.json"
            prov_path.write_bytes(prov)
            result = subprocess.run(
                [
                    "pypi-attestations",
                    "verify",
                    "pypi",
                    "--repository",
                    REPOSITORY,
                    "--provenance-file",
                    str(prov_path),
                    str(path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            print(result.stdout + result.stderr, end="")
            if result.returncode != 0:
                errors.append(f"{name}: attestation doğrulanamadı")
    for name in sorted(set(remote) - set(local)):
        errors.append(f"{name} dizinde var ama bu çalışmada derlenmedi")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("files")
    f.add_argument("--index", choices=sorted(HOSTS), required=True)
    f.add_argument("--version", required=True)
    f.add_argument("--dist", type=Path, required=True)
    f.add_argument(
        "--wait", type=int, default=600, help="sürümün dizinde görünmesi için en çok saniye"
    )
    sub.add_parser("requirements")
    args = ap.parse_args()
    if args.cmd == "requirements":
        print("\n".join(runtime_requirements(metadata.requires(PROJECT))))
        return 0
    errors = verify_files(args.index, args.version, args.dist, args.wait)
    for e in errors:
        print(f"✖ {e}", file=sys.stderr)
    if not errors:
        print(f"✔ {args.index}: tüm dosyalar derlenenle aynı ve attestation'ları doğrulandı")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
