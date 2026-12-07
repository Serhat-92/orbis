"""Sabitlenmiş (IP) URL'leri özgün ada geri çevirme (R13).

Web aracı ``http://app.example.com/`` yerine ``http://192.0.2.10/`` adresine (Host başlığı
``app.example.com``) istek gönderdiğinde çıktıdaki URL'ler IP içerir. Envanter ve diff ad
üzerinden çalışmalı: gözlemler saklanmadan önce sabitlenmiş köken özgün kökene çevrilir, IP
``ip`` niteliğinde korunur.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from urllib.parse import urlsplit

from orbis.core.models.observation import Observation

Pins = Sequence[tuple[str, str]]  # (sabitlenmiş köken, özgün köken)

_BOUNDARY = ("/", "?", "#")


def unpin_url(value: str, pins: Pins) -> str:
    """Değer sabitlenmiş kökenle başlıyorsa özgün kökene çevirir.

    Sınır kontrolü: ``http://1.2.3.4`` kökeni ``http://1.2.3.45/`` veya
    ``http://1.2.3.4:8080/`` ile eşleşmez.
    """
    for pinned, original in pins:
        if value == pinned or (value.startswith(pinned) and value[len(pinned)] in _BOUNDARY):
            return original + value[len(pinned) :]
    return value


def _host(origin: str) -> str:
    return urlsplit(origin).hostname or ""


def unpin_observation(obs: Observation, pins: Pins) -> Observation:
    if not pins:
        return obs
    attrs: dict[str, Any] = {}
    changed = False
    for key, value in obs.attributes.items():
        new = unpin_url(value, pins) if isinstance(value, str) else value
        changed |= new != value
        attrs[key] = new
    for pinned, original in pins:
        ip, name = _host(pinned), _host(original)
        if attrs.get("host") == ip:
            attrs["host"] = name
            changed = True
            if not attrs.get("ip"):
                attrs["ip"] = ip
    subject = unpin_url(obs.subject_key, pins)
    if not changed and subject == obs.subject_key:
        return obs
    return replace(obs, subject_key=subject, attributes=attrs)
