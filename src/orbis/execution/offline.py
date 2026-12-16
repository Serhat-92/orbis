"""Ağa çıkmadan araç sürümü öğrenme (sağlık denetimi).

Bazı araçlar (ör. ProjectDiscovery'nin Go araçları: dnsx, nuclei) ``-version`` ve ``-h`` dahil her
çağrıda, bayraklar ayrıştırılmadan önce dış bir adrese (``[2001:4860:4860::8888]:53``) UDP
``connect`` yapar; bu bir ağ bağlantısı denemesidir. Hiçbir bayrak bunu kapatmaz. Bu yüzden:

1. Sürüm, mümkünse **çalıştırmadan**, Go ikili dosyasının gömülü yapı bilgisinden okunur
   (``go install`` ile kurulan dosyalarda vardır).
2. Okunamazsa sürüm komutu yalnızca **boş bir ağ ad alanında** (``unshare -rn``: yalnızca
   loopback) çalıştırılır; orada hiçbir bağlantı kurulamaz.
3. İkisi de olmuyorsa araç çalıştırılmaz; sürüm "bilinmiyor" olarak raporlanır.
"""

from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path

GO_BUILDINFO_MAGIC = b"\xff Go buildinf:"
MAX_BINARY_BYTES = 512 * 1024 * 1024


def go_build_version(path: str | Path, module: str) -> str | None:
    """Go ikilisindeki ana modülün sürümü (``v1.3.1`` → ``1.3.1``); yoksa ``None``.

    Yapı bilgisinin ``modinfo`` metninde ``mod\\t<modül>\\t<sürüm>`` satırı aranır. Dosya
    çalıştırılmaz. ``(devel)`` (kaynaktan derlenmiş) sürüm sayılmaz.
    """
    try:
        p = Path(path)
        if p.stat().st_size > MAX_BINARY_BYTES:
            return None
        data = p.read_bytes()
    except OSError:
        return None
    if GO_BUILDINFO_MAGIC not in data:
        return None
    m = re.search(rb"(?:^|\n)mod\t" + re.escape(module.encode()) + rb"\t(v?[0-9][^\t\n]*)", data)
    if m is None:
        return None
    return m.group(1).decode("ascii", "replace").removeprefix("v")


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
