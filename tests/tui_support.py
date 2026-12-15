"""TUI testleri için deterministik bekleme.

Neden: sabit sayıda bekleme turu, mesaj **kabarma** zincirine yetmeyebilir. Örnek: kapsam
kontrolünde ``enter`` → ``Input.Submitted`` → üst konteynerler → ``ScopePane`` → thread worker
→ ``call_from_thread``. ``pilot.pause(0)`` her widget'ın kuyruğuna bir işaret koyar ve hepsinin
işlenmesini bekler (``_wait_for_screen``). Ama işleme sırasında bir üst widget'a gönderilen
mesaj, onun işaretinden **sonra** kuyruğa girer ve bir sonraki tura kalır: zincir her turda bir
widget ilerler. Eski yardımcı 3 tur yapıyordu; ``pilot.pause()`` (süre verilmeden) ayrıca
Textual'ın CPU tabanlı ``wait_for_idle`` uykusunu ekliyordu. Bu uyku sırasında olay döngüsü
zinciri kendiliğinden ilerletiyordu. Süreç CPU alamadığında (dar CI makinesi) bu "bedava"
ilerleme kayboluyor, zincir 3 turda tamamlanmıyordu (``test_scope_check_from_screen``, Python 3.12
CI; 2 çekirdeğe sabitlenip CPU aç bırakıldığında yerelde 40 tekrarda 1 kez yeniden üretildi).

``settle`` süreye ya da CPU sezgisine dayanmaz:

- her turda çalışan worker'ları ve animasyonları (ör. sekme alt çizgisi) bekler, sonra
  ``pilot.pause(0)``;
- widget ağacının **derinliği + 2** ardışık turda hiçbir worker çalışmıyorsa döner. Kabarma
  turda en fazla bir widget ilerlediğinden, başlamış her zincir bu turlarda biter. Yeni bir
  worker başlarsa sayım sıfırlanır.

Mesaj kuyruklarının boş olması **aranmaz**: periyodik zamanlayıcılar (üst çubuktaki saat,
``set_interval(1)``) kuyruğu sürekli doldurur. Yavaş bir makinede "iki tur üst üste boş kuyruk"
koşulu hiç sağlanmayabilir (ilk düzeltme denemesi CI'da bu yüzden zaman aşımına uğradı).

``wait_until`` ise belirli bir koşulu (ekrandaki karar, açılan ekran, dosyanın oluşması) yoklar;
uzun süren worker'ları beklemez. Zaman sınırları yalnızca emniyettir, bekleme süresi değildir.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from typing import Any

from textual.worker import WorkerCancelled

POLL = 0.01


def _running(app: Any) -> bool:
    return any(w.is_running for w in app.workers)


def _depth(app: Any) -> int:
    """Ekrandaki widget ağacının derinliği (kabarmanın en uzun yolu)."""
    return max((len(w.ancestors) for w in app.screen.walk_children(with_self=True)), default=1)


def _pending(app: Any) -> str:
    """Zaman aşımı teşhisi: çalışan worker'lar ve kuyruktaki mesaj türleri."""
    workers = [w.name for w in app.workers if w.is_running]
    kinds: dict[str, int] = {}
    for node in [app, *app.screen.walk_children(with_self=True)]:
        for msg in list(getattr(node._message_queue, "_queue", ())):
            key = f"{type(node).__name__}:{type(msg).__name__}"
            kinds[key] = kinds.get(key, 0) + 1
    return f"worker={workers} kuyruk={kinds}"


async def settle(app: Any, pilot: Any, timeout: float = 30.0) -> None:
    """Başlamış mesaj zincirleri ve worker'lar bitene kadar bekle (bkz. modül belgesi)."""
    deadline = time.monotonic() + timeout
    quiet = 0
    while quiet < _depth(app) + 2:
        # exclusive=True bir önceki worker'ı iptal ederse o iş bitmiş sayılır
        with contextlib.suppress(WorkerCancelled):
            await app.workers.wait_for_complete()
        await app.animator.wait_until_complete()  # sekme alt çizgisi vb. (anlık görüntüler)
        await pilot.pause(0)  # deterministik: _wait_for_screen + zamanlayıcı güncellemesi
        quiet = 0 if _running(app) else quiet + 1
        if time.monotonic() > deadline:
            raise AssertionError(f"TUI sessizleşmedi: {_pending(app)}")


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
