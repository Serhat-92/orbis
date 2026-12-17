"""Tek bir ölçüm işlemi (``run.py`` her işlemi ayrı süreçte çalıştırır; zirve bellek o süreçtir).

    python scripts/bench/op.py import httpx FILE
    python scripts/bench/op.py tui-open

CLI'da karşılığı olan işlemler (findings list, report, diff …) ``run.py``'de doğrudan ``orbis``
komutuyla ölçülür; burada yalnızca CLI'dan yapılamayanlar vardır.
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

from orbis.core.application import Application


async def _tui_open(app: Application) -> None:
    from orbis.tui.app import OrbisApp  # noqa: PLC0415
    from orbis.tui.panes.base import Pane  # noqa: PLC0415

    tui = OrbisApp(app)
    async with tui.run_test(size=(120, 40)) as pilot:
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            await pilot.pause(0.05)
            panes = list(tui.query(Pane))
            dash = [p for p in panes if p.id == "pane-dashboard"]
            if dash and dash[0].loaded and not any(w.is_running for w in tui.workers):
                return
        raise SystemExit("TUI açılışı zaman aşımı")


def main(argv: list[str]) -> None:
    app = Application(resolver=None)
    try:
        if argv[0] == "import":
            app.scans.import_file(argv[1], Path(argv[2]))
        elif argv[0] == "tui-open":
            app.health = _no_health  # type: ignore[method-assign,assignment]  # araç denetimi ölçülmez
            asyncio.run(_tui_open(app))
        else:
            raise SystemExit(f"bilinmeyen işlem: {argv[0]}")
    finally:
        app.close()


async def _no_health() -> dict[str, object]:
    return {}


if __name__ == "__main__":
    main(sys.argv[1:])
