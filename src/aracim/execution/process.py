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
        await asyncio.wait_for(proc.wait(), timeout=grace_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            proc.kill()
        await proc.wait()
    # Lider SIGTERM ile çıktıysa bile yetim çocukları temizle.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)


def is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0
