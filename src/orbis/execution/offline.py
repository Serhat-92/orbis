"""Ağa çıkmadan araç sürümü öğrenme (sağlık denetimi).

Bazı araçlar (ör. ProjectDiscovery'nin Go araçları: dnsx, nuclei) ``-version`` ve ``-h`` dahil her
çağrıda, bayraklar ayrıştırılmadan önce dış bir adrese (``[2001:4860:4860::8888]:53``) UDP
``connect`` yapar; bu bir ağ bağlantısı denemesidir. Hiçbir bayrak bunu kapatmaz. Bu yüzden:

1. Manifest ``go_module`` veriyorsa sürüm **yalnızca** Go ikili dosyasının gömülü yapı
   bilgisinden okunur; araç hiçbir durumda çalıştırılmaz. Yapı bilgisi yoksa sürüm "bilinmiyor"
   olur (ikiliyi çalıştırmaya geri dönülmez).
2. ``go_module`` yok ama ``version_probe_offline`` varsa sürüm komutu yalnızca **boş bir ağ ad
   alanında** (``unshare -rn``: yalnızca loopback) çalıştırılır; o da yoksa çalıştırılmaz.
"""

from __future__ import annotations

import asyncio
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

GO_BUILDINFO_MAGIC = b"\xff Go buildinf:"
MAX_BINARY_BYTES = 512 * 1024 * 1024


_WRAPPER = re.compile(rb'^\s*exec\s+["\']?(/[^\s"\']+)["\']?\s+"\$@"\s*$', re.MULTILINE)
MAX_WRAPPER_BYTES = 4096


def _read(path: Path) -> bytes | None:
    try:
        if path.stat().st_size > MAX_BINARY_BYTES:
            return None
        return path.read_bytes()
    except OSError:
        return None


def _unwrap(path: Path) -> Path:
    """Dağıtım paketlerinin basit sarmalayıcısı (ör. Kali ``/usr/bin/nuclei``: ``#!/bin/sh`` +
    ``exec /usr/share/nuclei/nuclei "$@"``) → asıl ikili. Yalnızca tek düzey, yalnızca mutlak yol
    ve yalnızca bu kalıp; betik çalıştırılmaz, yalnızca okunur."""
    try:
        if path.stat().st_size > MAX_WRAPPER_BYTES:
            return path
        head = path.read_bytes()
    except OSError:
        return path
    if not head.startswith(b"#!"):
        return path
    m = _WRAPPER.search(head)
    return Path(m.group(1).decode("utf-8", "replace")) if m else path


@dataclass(frozen=True)
class GoVersion:
    """Go yapı bilgisinin okunması (çalıştırmadan).

    ``kind``: ``ok`` (sürüm var), ``devel`` (doğru modül ama sürümsüz, kaynaktan derlenmiş),
    ``other`` (Go ikilisi ama başka bir modül), ``not-go`` (Go ikilisi değil ya da okunamadı).
    ``core`` karşılaştırma için ``X.Y.Z``; ``full`` olduğu gibi (sözde sürümler dahil).
    """

    kind: str
    core: str | None = None
    full: str | None = None
    binary: str | None = None
    module: str | None = None


def go_build_version(path: str | Path, module: str) -> GoVersion:
    """Go ikilisindeki ana modül ve sürümü. **Dosya çalıştırılmaz.**

    Yapı bilgisinin ``modinfo`` metninde ``mod\\t<modül>\\t<sürüm>`` satırı aranır. Basit bir
    ``exec`` sarmalayıcısı bir düzey izlenir.
    """
    binary = _unwrap(Path(path))
    data = _read(binary)
    if data is None or GO_BUILDINFO_MAGIC not in data:
        return GoVersion("not-go", binary=str(binary))
    main = re.search(rb"(?:^|\n)mod\t([^\t\n]+)\t([^\t\n]+)", data)
    found = main.group(1).decode("utf-8", "replace") if main else None
    if found != module:
        return GoVersion("other", binary=str(binary), module=found)
    raw = main.group(2).decode("ascii", "replace") if main else ""
    if not re.match(r"v?[0-9]", raw):
        return GoVersion("devel", full=raw, binary=str(binary), module=found)
    full = raw.removeprefix("v")
    core = re.match(r"[0-9]+(?:\.[0-9]+){0,2}", full)
    return GoVersion("ok", core.group(0) if core else full, full, str(binary), found)


_NETNS: bool | None = None


async def netns_available() -> bool:
    """``unshare -rn`` (ayrıcalıksız ağ ad alanı) çalışıyor mu? Süreç başına bir kez denenir."""
    global _NETNS  # noqa: PLW0603 — süreç ömrü boyunca önbellek
    if _NETNS is not None:
        return _NETNS
    exe = shutil.which("unshare")
    ok = False
    if exe is not None:
        try:
            proc = await asyncio.create_subprocess_exec(
                exe,
                "-rn",
                "true",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL,
            )
            ok = await asyncio.wait_for(proc.wait(), timeout=5) == 0
        except (OSError, TimeoutError):
            ok = False
    _NETNS = ok
    return ok
