"""``orbis tui``: Textual arayüzü (spec 6.3). TUI, CLI'yı alt süreç olarak çağırmaz; aynı
Application Core servislerini doğrudan kullanır."""

from __future__ import annotations

from orbis.cli.state import STATE


def tui_command() -> None:
    """Terminal arayüzünü aç (klavye: ? tüm kısayollar)."""
    application = STATE.app
    application.layout  # noqa: B018 — aktif workspace yoksa TUI açılmadan E1006 (çıkış 2)
    from orbis.tui.app import OrbisApp  # noqa: PLC0415 — Textual yalnızca TUI'de yüklenir

    OrbisApp(application).run()
