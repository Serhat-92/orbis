"""Ekran tabanı: veri worker'da alınır, arayüz ana iş parçacığında güncellenir."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from rich.text import Text
from textual._context import NoActiveAppError
from textual.containers import Vertical
from textual.widget import Widget
from textual.widgets import DataTable

from orbis.core.exceptions import OrbisError
from orbis.core.services.views import ViewService
from orbis.tui.text import plain

if TYPE_CHECKING:
    from orbis.tui.app import OrbisApp
    from orbis.tui.controller import Controller


class Pane(Vertical):
    """Bir sekmenin içeriği. ``fetch`` (iş parçacığı) → ``show`` (UI)."""

    loaded = False

    @property
    def views(self) -> ViewService:
        return cast("OrbisApp", self.app).bridge.application.views

    def reload(self) -> None:
        self.loaded = True
        self.run_worker(self._fetch, thread=True, exclusive=True, group=f"load-{self.id}")

    def _fetch(self) -> None:
        try:
            data = self.fetch()
        except OrbisError as exc:
            self.deliver(self.show_error, exc)
            return
        self.deliver(self.show, data)

    def deliver(self, fn: Callable[..., object], *args: Any) -> None:
        """Worker iş parçacığından: sonucu ana iş parçacığında arayüze uygula.

        Uygulama kapanıyorsa (``App.is_running`` kapanışın ilk adımında düşer, widget'lar
        sökülmeden önce) ya da ekran DOM'da değilse sonuç bırakılır. Aksi hâlde kapanırken
        biten bir worker, alt widget'ları sökülmüş ekranda ``query_one`` ile ``NoMatches``
        fırlatıp uygulamayı çökertiyordu (ör. öneriler yüklenirken çıkış).

        Textual thread worker'ında etkin uygulama bağlamı yoktur; ``self.app`` DOM'da yukarı
        yürüyerek bulunur. Ekran sökülmüşse bu ``NoActiveAppError`` verir: sonuç bırakılır.
        """
        try:
            app = self.app
        except NoActiveAppError:
            return

        def apply() -> None:
            if app.is_running and self.is_attached:
                fn(*args)

        app.call_from_thread(apply)

    def fetch(self) -> Any:  # pragma: no cover - alt sınıflar
        raise NotImplementedError

    def show(self, data: Any) -> None:  # pragma: no cover - alt sınıflar
        raise NotImplementedError

    def focus_main(self) -> None:
        """Sekme açılınca klavye odağı ekranın ana tablosuna/ağacına (DoD 4: yalnızca klavye).

        Odak zaten bu sekmedeki bir widget'taysa dokunulmaz. Textual sekme etkinleşme iletisini
        geç ve birden çok yerden gönderebilir (``TabbedContent._watch_active`` ve sekme tıklaması);
        geç gelen ileti, kullanıcının sekmede seçtiği alandan (ör. kapsam kontrolü kutusu) odağı
        ana tabloya geri alıyordu (R16, ``test_scope_check_from_screen``)."""
        focused = self.app.focused
        if focused is not None and self in focused.ancestors:
            return
        for widget in self.query("DataTable, Tree"):
            if getattr(widget, "show_cursor", True) and widget.can_focus:
                # Odak kuyrukta verilir; sekme o arada değiştiyse gizli tabloya odak verilmez.
                self.app.call_later(self._focus_if_shown, widget)
                return

    def _focus_if_shown(self, widget: Widget) -> None:
        shown = all(n.display for n in self.ancestors_with_self if isinstance(n, Widget))
        if self.is_attached and shown:
            widget.screen.set_focus(widget)

    @property
    def controller(self) -> Controller:
        return cast("Controller", self.app)

    def show_error(self, exc: OrbisError) -> None:
        self.notify(plain(f"{exc.code} {exc.what}").plain, severity="error")


def table(*columns: str, cursor: bool = True, id_: str | None = None) -> DataTable[Text]:
    t: DataTable[Text] = DataTable(
        cursor_type="row" if cursor else "none",
        zebra_stripes=True,
        show_cursor=cursor,
        id=id_,
    )
    t.orbis_columns = columns  # type: ignore[attr-defined]
    for col in columns:
        t.add_column(col)
    return t


def refill(t: DataTable[Text], rows: list[list[Text]], max_width: int = 60) -> None:
    """Tabloyu yeniden doldurur; sütun genişlikleri içerikten açıkça hesaplanır.

    Textual'ın otomatik genişliği ``clear()`` sonrası (özellikle art arda iki doldurmada)
    başlık genişliğinde kalabiliyordu; hücreler kesiliyor, başlıklar kayıyordu.
    """
    cursor = t.cursor_row
    labels: tuple[str, ...] = getattr(t, "orbis_columns", ())
    widths = [len(label) for label in labels]
    for r in rows:
        for i, cell in enumerate(r[: len(widths)]):
            widths[i] = min(max(widths[i], cell.cell_len), max_width)
    t.clear(columns=True)
    for label, width in zip(labels, widths, strict=True):
        t.add_column(label, width=width)
    for r in rows:
        t.add_row(*r)
    if rows and t.show_cursor:
        t.move_cursor(row=min(max(cursor, 0), len(rows) - 1))


def row(*cells: object) -> list[Text]:
    """Her hücre ``Text``: DataTable metni markup olarak yorumlamaz (T9)."""
    return [c if isinstance(c, Text) else plain("—" if c is None else c) for c in cells]
