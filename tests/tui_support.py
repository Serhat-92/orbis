"""TUI testleri için deterministik bekleme.

Neden: ``pilot.pause()`` (bekleme süresi verilmeden) Textual'ın ``wait_for_idle``'ını kullanır.
Bu, sürecin **kendi CPU süresine** bakarak "boşta" kararı verir: 20 ms içinde 1 ms'den az CPU
harcandıysa boştadır. CPU'su dar bir CI makinesinde süreç işlemci alamadığında da CPU süresi
artmaz; yani mesajlar hâlâ kuyruktayken "boşta" görünür. Sabit sayıda ``pause`` turu bu yüzden
kimi zaman yetmez (``test_scope_check_from_screen``, Python 3.12 CI; 2 çekirdeğe sabitlenip
CPU aç bırakıldığında yerelde 40 tekrarda 1 kez yeniden üretildi).

``settle`` (uzun süren iş yokken) sezgi kullanmaz:

- çalışan worker'ları ve animasyonları (ör. sekme alt çizgisi) bekler;
- ``pilot.pause(0)`` ile her widget'ın kuyruğuna bir işaret koyar ve hepsinin işlenmesini
  bekler (``_wait_for_screen``);
- iki ardışık turda hiçbir worker çalışmıyor ve hiçbir mesaj kuyruğu dolu değilse döner.

İşleme sırasında doğan mesajlar (ör. ``Input.Submitted``'ın üst widget'a kabarması) bir
sonraki turda yakalanır. ``wait_until`` ise belirli bir koşulu (ekrandaki karar, açılan ekran,
dosyanın oluşması) yoklar; uzun süren worker'ları beklemez. Zaman sınırları yalnızca emniyettir,
bekleme süresi değildir.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from typing import Any

from textual.worker import WorkerCancelled

QUIET_ROUNDS = 2
POLL = 0.01


def _busy(app: Any) -> bool:
    if any(w.is_running for w in app.workers):
        return True
    nodes = [app, *app.screen.walk_children(with_self=True)]
    return any(node.message_queue_size for node in nodes)


async def settle(app: Any, pilot: Any, timeout: float = 30.0) -> None:
    """Uygulama sessizleşene kadar bekle (worker yok, mesaj kuyrukları boş)."""
    deadline = time.monotonic() + timeout
    quiet = 0
    while quiet < QUIET_ROUNDS:
        # exclusive=True bir önceki worker'ı iptal ederse o iş bitmiş sayılır
        with contextlib.suppress(WorkerCancelled):
            await app.workers.wait_for_complete()
        await app.animator.wait_until_complete()  # sekme alt çizgisi vb. (anlık görüntüler)
        await pilot.pause(0)  # deterministik: _wait_for_screen + zamanlayıcı güncellemesi
        quiet = 0 if _busy(app) else quiet + 1
        if time.monotonic() > deadline:
            raise AssertionError("TUI sessizleşmedi (worker veya mesaj kuyruğu)")


async def wait_until(
    app: Any, pilot: Any, cond: Callable[[], bool], what: str, timeout: float = 30.0
) -> None:
    """Koşul doğru olana kadar bekle. Her turda ``pilot.pause(0)`` (deterministik kuyruk
    boşaltma) yapılır ve koşul yoklanır; uzun süren bir worker'ın bitmesi beklenmez (ör. iptal
    edilecek bir tarama). Koşul doğrulanınca ekran bir kez daha işlenir. Zaman sınırı emniyettir."""
    deadline = time.monotonic() + timeout
    while True:
        await pilot.pause(0)
        if cond():
            await pilot.pause(0)
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"zaman aşımı: {what}")
        await asyncio.sleep(POLL)  # yoklama aralığı; sonuç koşula bağlı, süreye değil
