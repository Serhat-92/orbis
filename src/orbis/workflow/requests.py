"""Bir workflow adımını taramaya çevirme (spec 11.4: "Workflow hiçbir doğrulamayı atlamaz").

Çıktı, doğrudan CLI'ın ürettiği ``ScanRequest`` ile **aynı biçimdedir**; ardından
``ScanService.prepare`` aynı yoldan geçer: adaptörün girdi doğrulaması (hedef sınıflandırma,
seçenek-benzeri hedef reddi), profil kontrolü, kapsam kararı, IP sabitleme ve önizleme.
Bu modül süreç başlatmaz ve ``execution`` katmanını bilmez.
"""

from __future__ import annotations

from typing import Any

from orbis.adapters.base import ScanRequest
from orbis.i18n import _
from orbis.workflow.expressions import Context, ExpressionError, render_value
from orbis.workflow.schema import Step

_TARGET_KEYS = ("targets", "target", "url")


def _targets(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return tuple(value)
    raise ExpressionError(_("hedef bir metin ya da metin listesi olmalı"), code="E7017")


def step_request(step: Step, ctx: Context) -> ScanRequest:
    """Adaptör adımı → ``ScanRequest``. Builtin adımlar tarama üretmez."""
    if step.is_builtin:
        raise ValueError(_("{uses} bir tarama adımı değil").format(uses=step.uses))
    w = render_value(step.with_, ctx)
    key = next((k for k in _TARGET_KEYS if k in w), None)
    if key is None:
        raise ExpressionError(_("{id}: hedef alanı yok").format(id=step.id), code="E7017")
    # CLI ile aynı seçenek anahtarları (cli/commands/scan.py): ports, timeout, wordlist
    options: dict[str, object] = {}
    if w.get("ports"):
        options["ports"] = str(w["ports"])
    if step.timeout:
        options["timeout"] = step.timeout
    if w.get("wordlist"):
        options["wordlist"] = str(w["wordlist"])
    return ScanRequest(
        targets=_targets(w[key]),
        profile=str(w.get("profile", "standard")),
        options=options,
    )
