"""Çalışma kilidi: aynı workflow çalışması iki süreçte aynı anda yürütülemez (spec 11.7).

POSIX ``flock`` kullanılır: kilidi tutan süreç ölürse (SIGKILL dahil) işletim sistemi kilidi
bırakır; bu yüzden "kilit alınabiliyor ama çalışma RUNNING görünüyor" durumu, önceki yürütücünün
çöktüğünü güvenilir biçimde gösterir. Kilit dosyası sahibin pid'ini tutar (başka terminalden
``cancel`` için).
"""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from types import TracebackType

from orbis.core.exceptions import OrbisError
from orbis.i18n import _

try:  # pragma: no cover - platforma bağlı
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]


class RunBusyError(OrbisError):
    code = "E7020"


class RunLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._fd: int | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            pid = holder_pid(self.path)
            raise RunBusyError(
                _("Bu çalışma şu anda başka bir süreç tarafından yürütülüyor")
                + (_(" (pid {pid}).").format(pid=pid) if pid else "."),
                fix=_(
                    "orbis workflow status <run>  ·  durdurmak için: orbis workflow cancel <run>"
                ),
            ) from exc
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        os.fsync(fd)
        self._fd = fd

    def release(self) -> None:
        if self._fd is None:
            return
        with contextlib.suppress(OSError):
            os.ftruncate(self._fd, 0)
        os.close(self._fd)  # kapanış kilidi de bırakır
        self._fd = None

    def __enter__(self) -> RunLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()


def holder_pid(path: Path) -> int | None:
    """Kilit tutuluyorsa sahibin pid'i; tutulmuyorsa None."""
    if not path.exists():
        return None
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return None
    try:
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                pass  # tutuluyor
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
                return None  # kimse tutmuyor
        text = os.read(fd, 32).decode(errors="replace").strip()
        return int(text) if text.isdigit() else None
    finally:
        os.close(fd)
