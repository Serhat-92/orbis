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

- her turda çalışan worker'ları ve animasyonları bekler (testler animasyonsuz çalışır,
  tests/conftest.py; kalan animatör beklemesi süre sınırıyla korunur), sonra
  ``pilot.pause(0)``;
- widget ağacının **derinliği + 2** ardışık turda hiçbir worker çalışmıyorsa döner. Kabarma
  turda en fazla bir widget ilerlediğinden, başlamış her zincir bu turlarda biter. Yeni bir
  worker başlarsa sayım sıfırlanır.

Mesaj kuyruklarının boş olması **aranmaz**: periyodik zamanlayıcılar (üst çubuktaki saat,
``set_interval(1)``) kuyruğu sürekli doldurur. Yavaş bir makinede "iki tur üst üste boş kuyruk"
koşulu hiç sağlanmayabilir (ilk düzeltme denemesi CI'da bu yüzden zaman aşımına uğradı).

Zaman aşımında hata iletisi her turun kaydını özetler (beklenen worker'lar, worker / animasyon /
``pause`` süreleri, tur sonunda çalışan worker'lar). Bitişteki anlık durum yetmiyor: CI'da (Python
3.12, yavaş makine) ``worker=[] kuyruk={}`` ile zaman aşımı görüldü; süreyi tüketen iş rapor
yazılırken bitmişti.

``wait_until`` ise belirli bir koşulu (ekrandaki karar, açılan ekran, dosyanın oluşması) yoklar;
uzun süren worker'ları beklemez. Zaman sınırları yalnızca emniyettir, bekleme süresi değildir.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class _Round:
    """Bir ``settle`` turunun kaydı: beklenen worker'lar, aşama süreleri, tur sonunda çalışanlar."""

    awaited: tuple[str, ...]
    workers: float
    animation: float
    pause: float
    started: tuple[str, ...]

    @property
    def total(self) -> float:
        return self.workers + self.animation + self.pause

    def __str__(self) -> str:
        return (
            f"bekle={list(self.awaited)} worker={self.workers:.2f}s "
            f"animasyon={self.animation:.2f}s pause={self.pause:.2f}s "
            f"sonra_çalışan={list(self.started)}"
        )


def _animator(app: Any) -> str:
    """Animasyon beklemesi bitmediğinde animatörün iç durumu (Textual'ın özel alanları; yalnızca
    teşhis). Yerelde bir kez, worker ve kuyruk boşken bu bekleme 970 s sürdü."""
    a = app.animator
    timer = getattr(a, "_timer", None)
    return (
        f"çalışan={list(getattr(a, '_animations', {}))} "
        f"planlı={list(getattr(a, '_scheduled', {}))} "
        f"boşta={a._idle_event.is_set()} bitti={a._complete_event.is_set()} "
        f"zamanlayıcı_etkin={getattr(getattr(timer, '_active', None), 'is_set', lambda: None)()} "
        f"zamanlayıcı_görevi={getattr(timer, '_task', None)!r}"
    )


def _left(deadline: float) -> float:
    return max(0.0, deadline - time.monotonic())


def _label(worker: Any) -> str:
    return f"{worker.group}:{worker.name}"


def _report(app: Any, rounds: list[_Round], quiet: int, elapsed: float) -> str:
    """Zaman aşımı teşhisi. Bitişteki anlık durum tek başına yetmez (CI'da ``worker=[]
    kuyruk={}`` görüldü: süreyi tüketen iş, rapor yazılırken çoktan bitmişti). Bu yüzden
    tur sayısı, sıfırlamalar, en yavaş turlar ve son turlar da yazılır."""
    resets = sum(1 for r in rounds if r.started)
    slowest = sorted(rounds, key=lambda r: r.total, reverse=True)[:3]
    lines = [
        f"TUI sessizleşmedi ({elapsed:.1f}s): {_pending(app)} tur={len(rounds)} "
        f"sıfırlama={resets} sessiz={quiet}/{_depth(app) + 2}",
        "en yavaş turlar:",
        *(f"  {r}" for r in slowest),
        "son turlar:",
        *(f"  {r}" for r in rounds[-5:]),
    ]
    return "\n".join(lines)


async def settle(app: Any, pilot: Any, timeout: float = 30.0) -> None:
    """Başlamış mesaj zincirleri ve worker'lar bitene kadar bekle (bkz. modül belgesi)."""
    start = time.monotonic()
    deadline = start + timeout
    quiet = 0
    rounds: list[_Round] = []
    while quiet < _depth(app) + 2:
        t0 = time.monotonic()
        awaited = tuple(_label(w) for w in app.workers if w.is_running)
        # Süre sınırı her beklemeyi kapsar; aşılırsa hangi aşamada kalındığı raporlanır.
        # Worker beklemesi shield içinde: zaman aşımı worker'ları iptal etmesin.
        # exclusive=True bir önceki worker'ı iptal ederse o iş bitmiş sayılır.
        workers = asyncio.ensure_future(app.workers.wait_for_complete())
        try:
            with contextlib.suppress(WorkerCancelled):
                await asyncio.wait_for(asyncio.shield(workers), _left(deadline))
        except TimeoutError:
            workers.cancel()
            rounds.append(_Round(awaited, time.monotonic() - t0, 0.0, 0.0, ()))
            raise AssertionError(
                f"{_report(app, rounds, quiet, time.monotonic() - start)}\n"
                f"worker bitmedi: {[_label(w) for w in app.workers if w.is_running]}"
            ) from None
        t1 = time.monotonic()
        try:  # sekme alt çizgisi vb. (anlık görüntüler)
            await asyncio.wait_for(app.animator.wait_until_complete(), _left(deadline))
        except TimeoutError:
            rounds.append(_Round(awaited, t1 - t0, time.monotonic() - t1, 0.0, ()))
            raise AssertionError(
                f"{_report(app, rounds, quiet, time.monotonic() - start)}\n"
                f"animasyon bitmedi: {_animator(app)}"
            ) from None
        t2 = time.monotonic()
        await pilot.pause(0)  # deterministik: _wait_for_screen + zamanlayıcı güncellemesi
        t3 = time.monotonic()
        started = tuple(_label(w) for w in app.workers if w.is_running)
        quiet = 0 if started else quiet + 1
        rounds.append(_Round(awaited, t1 - t0, t2 - t1, t3 - t2, started))
        if time.monotonic() > deadline:
            raise AssertionError(_report(app, rounds, quiet, time.monotonic() - start))


def state_of(app: Any) -> str:
    """Zaman aşımı iletisinde "son durum": etkin ekran ve sekme, odaktaki widget, son bildirimler,
    worker'lar, kuyruk. Bildirimler, bir tuşun yanlış sekmede işlendiğini gösterebilir (R16)."""
    focused = app.focused
    where = f"{type(focused).__name__}#{focused.id}" if focused is not None else None
    tab = getattr(app, "active_tab", None)
    notes = [str(n.message)[:60] for n in list(getattr(app, "_notifications", ()))[-3:]]
    return f"ekran={type(app.screen).__name__} sekme={tab} odak={where} bildirim={notes} {_pending(app)}"


async def wait_until(
    app: Any,
    pilot: Any,
    cond: Callable[[], bool],
    what: str,
    timeout: float = 30.0,
    state: Callable[[], str] | None = None,
) -> None:
    """Koşul doğru olana kadar bekle. Her turda ``pilot.pause(0)`` (deterministik kuyruk
    boşaltma) yapılır ve koşul yoklanır; uzun süren bir worker'ın bitmesi beklenmez (ör. iptal
    edilecek bir tarama). Koşul doğrulanınca ekran bir kez daha işlenir. Zaman sınırı emniyettir.

    Zaman aşımında ileti beklenen koşulu (``what``) ve son durumu yazar: ``state`` verilmişse
    onun çıktısı (ör. imleç satırı, ekrandaki metin), ek olarak ``state_of`` (ekran, odak,
    worker'lar, kuyruk)."""
    deadline = time.monotonic() + timeout
    while True:
        await pilot.pause(0)
        if cond():
            await pilot.pause(0)
            return
        if time.monotonic() > deadline:
            extra = f" {state()}" if state is not None else ""
            raise AssertionError(
                f"zaman aşımı ({timeout:.0f} sn): {what} — son durum:{extra} {state_of(app)}"
            )
        await asyncio.sleep(POLL)  # yoklama aralığı; sonuç koşula bağlı, süreye değil


async def focus(app: Any, pilot: Any, widget: Any, timeout: float = 30.0) -> None:
    """Widget'a odak ver ve odağın gerçekten ona geçmesini bekle.

    ``Widget.focus()`` odağı hemen değil ``call_later`` ile verir. Ardından basılan tuşların bu
    widget'a gitmesi için test önce odağın geçtiğini görmelidir."""
    widget.focus()
    await wait_until(
        app,
        pilot,
        lambda: app.focused is widget,
        f"odak {type(widget).__name__}#{widget.id}",
        timeout,
    )


async def show_tab(app: Any, pilot: Any, key: str, timeout: float = 30.0) -> None:
    """Sekme tuşuna bas ve sekme gerçekten hazır olana kadar bekle: etkin, yüklü ve (sekmenin bir
    ana tablosu/ağacı varsa) odak onda. Ardından gelen tuş (ör. ``n``) bu sekmeye göre işlenir.

    Neden: ``n`` uygulama düzeyinde bir bağlamadır ve etkin sekmenin ``action_new``'ine gider;
    sekme geçişi tamamlanmadan işlenirse form açılmaz (R16, ``test_workflow_start_approve_from_tui``).
    """
    from orbis.tui.app import TABS  # yalnızca TUI testleri kullanır

    tab = next(t for t, k, *_ in TABS if k == key)
    await pilot.press(key)
    pane = app.pane(tab)

    def ready() -> bool:
        if app.active_tab != tab or not getattr(pane, "loaded", True):
            return False
        targets = [
            w
            for w in pane.query("DataTable, Tree")
            if getattr(w, "show_cursor", True) and w.can_focus
        ]
        return not targets or app.focused is targets[0]

    await wait_until(
        app,
        pilot,
        ready,
        f"sekme {tab} hazır (etkin, yüklü, odak ana tabloda)",
        timeout,
        state=lambda: f"yüklü={getattr(pane, 'loaded', None)}",
    )
    await settle(app, pilot)
