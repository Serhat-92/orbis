"""Süreç grubu ve sinyal yönetimi."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
from collections.abc import Mapping

SAFE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")


def minimal_env(overrides: Mapping[str, str] | None = None) -> dict[str, str]:
    """Kullanıcının tüm ortamı aktarılmaz; yalnızca bilinen anahtarlar."""
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.setdefault("LANG", "C.UTF-8")
    if overrides:
        env.update(overrides)
    return env


async def leader_exit(proc: asyncio.subprocess.Process, poll_s: float = 0.05) -> int:
    """Grup liderinin çıkışını bekler; pipe'ların kapanmasını beklemez.

    Python 3.12'de ``Process.wait()``, süreç bitse bile tüm pipe'lar kapanana kadar
    dönmez. Lider çıkıp bir alt süreç (yetim) stdout'u açık tutarsa, ``wait()``
    o alt süreç yaşadıkça bekler. ``returncode`` ise çocuk izleyicisi çıkışı
    gördüğü anda dolar.
    """
    while proc.returncode is None:
        await asyncio.sleep(poll_s)
    return proc.returncode


async def terminate_group(proc: asyncio.subprocess.Process, grace_s: float = 10.0) -> None:
    """SIGTERM → bekle → SIGKILL; tüm süreç grubuna uygulanır."""
    if proc.returncode is not None:
        # Lider bitti ama gruptaki çocuklar yaşıyor olabilir.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        # Ör. sudo ile yükseltilmiş süreç: grup lideri sinyal alamıyorsa doğrudan
        # sürece gönder; sudo SIGTERM'i yükseltilmiş komuta iletir.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            proc.terminate()
    try:
        await asyncio.wait_for(leader_exit(proc), timeout=grace_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            proc.kill()
        await leader_exit(proc)
    # Lider SIGTERM ile çıktıysa bile yetim çocukları temizle.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)


def is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0
