"""WhatWeb adaptörü, yalnızca ``orbis.sdk`` ile: manifest + üç satırlık araç argümanı."""

from __future__ import annotations

from orbis.sdk import BaseAdapter, ScanRequest, Target

from .parser import SdkWebJsonParser


class SdkWebAdapter(BaseAdapter):
    id = "sdkweb"
    parsers = (SdkWebJsonParser(),)

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # Yönlendirmeler kapsam dışına çıkabilir; takip kapalı (spec 10.4).
        return ["--color=never", "--no-errors", "--follow-redirect=never"]
