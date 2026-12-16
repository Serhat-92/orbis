"""``verified.yaml`` için sürüm girdisi üretir (ADR-012; bakımcı aracı).

    python scripts/verified_entry.py <dağıtım> [--wheel dist/x.whl] [--publisher <kimlik>]

Kurulu dağıtımın ``.py``/``.yaml`` dosyalarının özetini (``files_sha256``, orbis'in yüklemede
hesapladığıyla aynı) ve verilirse wheel dosyasının SHA-256'sını yazar. Ağ kullanmaz. Bakımcı,
girdiyi kayda eklemeden önce sürümün PyPI attestation'ını ayrıca doğrular ve ``publisher``'ı
yazar (docs/plugin-guide/10-verified.md).
"""

from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import Distribution, distribution
from pathlib import Path

import yaml

from orbis.plugins.trust import files_digest, normalize_dist


def entry(
    dist: Distribution, wheel: Path | None = None, publisher: str | None = None
) -> dict[str, object]:
    name = normalize_dist(str(dist.metadata["Name"]))
    item: dict[str, object] = {"files_sha256": files_digest(dist)}
    if wheel is not None:
        item["wheel_sha256"] = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if publisher:
        item["publisher"] = publisher
    return {name: {"versions": {str(dist.version): item}}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dist")
    ap.add_argument("--wheel", type=Path)
    ap.add_argument("--publisher")
    args = ap.parse_args()
    data = entry(distribution(args.dist), args.wheel, args.publisher)
    print(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
