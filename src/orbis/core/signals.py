"""SIGTERM ve SIGHUP'ı (terminal kapandı) Ctrl+C ile aynı iptal yoluna bağlar.

Araçlar kendi oturumlarında (``start_new_session``) çalışır; orbis bu sinyallerle varsayılan
biçimde ölürse araç yetim kalıp çalışmaya devam eder. SIGKILL yakalanamaz: o durumda araç
yetim, kayıt ``RUNNING`` kalır.
"""

from __future__ import annotations

import asyncio
import os
import signal
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

# Windows'ta SIGHUP yok
SIGHUP: signal.Signals | None = getattr(signal, "SIGHUP", None)


def install(sig: signal.Signals | None, callback: Callable[[], object]) -> Callable[[], None]:
    """``sig`` geldiğinde olay döngüsünde ``callback``; dönen işlev işleyiciyi kaldırır.

    Yok sayılan sinyal öyle kalır (``nohup``). İşleyici kurulamıyorsa (ana iş parçacığı değil,
    Windows) hiçbir şey değişmez."""
    if sig is None or signal.getsignal(sig) is signal.SIG_IGN:
        return lambda: None
    loop = asyncio.get_running_loop()
    try:
        loop.add_signal_handler(sig, callback)
    except (NotImplementedError, RuntimeError, ValueError):  # pragma: no cover - platform
        return lambda: None

    def remove() -> None:
        loop.remove_signal_handler(sig)

    return remove


def on_hangup(callback: Callable[[], object]) -> Callable[[], None]:
    """Terminal kapanınca ``callback``; dönen işlev işleyiciyi kaldırır.

    Önce terminale bağlı stdout/stderr ``/dev/null``'a yönlendirilir: ölü terminale yazmak
    temizliği yarıda kesebilir, çıkış kodunu bozar, TUI'yi kilitleyebilir. Dosyaya ya da
    boruya bağlı çıktılara dokunulmaz."""
    terminal = [fd for fd in (1, 2) if os.isatty(fd)]

    def hangup() -> None:
        null = os.open(os.devnull, os.O_WRONLY)
        for fd in terminal:
            os.dup2(null, fd)
        os.close(null)
        callback()

    return install(SIGHUP, hangup)


def _cancel_current() -> Callable[[], None]:
    """Geçerli görevi bir kez iptal eden işlev. İptal zaten sürüyorsa (yinelenen ya da başka
    bir sinyal, Ctrl+C) bir şey yapmaz: aracın süreç grubunun kapatılması yarıda kalmamalı."""
    task = asyncio.current_task()

    def cancel() -> None:
        if task is not None and not task.cancelling():
            task.cancel()

    return cancel


@contextmanager
def _removing(remove: Callable[[], None]) -> Iterator[None]:
    try:
        yield
    finally:
        remove()


def cancel_on_sigterm() -> AbstractContextManager[None]:
    """Blok sürerken SIGTERM geçerli görevi iptal eder (CLI, TUI, workflow yürütücüsü)."""
    return _removing(install(signal.SIGTERM, _cancel_current()))


def cancel_on_hangup() -> AbstractContextManager[None]:
    """Blok sürerken terminalin kapanması geçerli görevi iptal eder. Yalnızca CLI: TUI
    terminalsiz yaşayamaz, orada uygulamanın kendisi kapanır (``OrbisApp``)."""
    return _removing(on_hangup(_cancel_current()))
