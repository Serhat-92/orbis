"""SIGTERM'i Ctrl+C ile aynı iptal yoluna bağlar.

Araçlar kendi oturumlarında (``start_new_session``) çalışır; orbis SIGTERM ile varsayılan
biçimde ölürse araç yetim kalıp çalışmaya devam eder. SIGKILL yakalanamaz: o durumda araç
yetim, kayıt ``RUNNING`` kalır.
"""

from __future__ import annotations

import asyncio
import signal
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def cancel_on_sigterm() -> Iterator[None]:
    """Blok sürerken SIGTERM, geçerli görevi **bir kez** iptal eder. Yinelenen sinyal yok
    sayılır: iptal sırasında aracın süreç grubunun kapatılması yarıda kalmamalı.

    Sinyal işleyicisi kurulamıyorsa (ana iş parçacığı değil, Windows) blok olduğu gibi çalışır."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    requested = False

    def cancel() -> None:
        nonlocal requested
        if task is not None and not requested:
            requested = True
            task.cancel()

    try:
        loop.add_signal_handler(signal.SIGTERM, cancel)
    except (NotImplementedError, RuntimeError, ValueError):  # pragma: no cover - platform
        yield
        return
    try:
        yield
    finally:
        loop.remove_signal_handler(signal.SIGTERM)
