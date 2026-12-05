"""Web parser'ları için ortak yardımcılar."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from aracim.core.exceptions import InvalidTargetError
from aracim.core.models.observation import OBS_ENDPOINT, OBS_TECHNOLOGY, Observation, technology_key
from aracim.normalize import normalize_url
from aracim.normalize.technology import normalize_technology

MAX_JSON_BYTES = 256 * 1024 * 1024
MAX_LINE_BYTES = 4 * 1024 * 1024
MAX_TEXT_FIELD = 1024
# Sürüm alanı hedefin kontrolündeki veriyi taşıyabilir; yalnızca sürüme benzeyen değerler.
_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+:_~-]{0,63}$")


def clean_version(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if _VERSION_RE.match(text) else None


def clip(value: object, limit: int = MAX_TEXT_FIELD) -> str | None:
    if value is None:
        return None
    s = str(value)
    return s[:limit]


def as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def endpoint_observation(
    url: str,
    parser_id: str,
    locator: str,
    *,
    status: int | None = None,
    length: int | None = None,
    title: str | None = None,
    redirect: str | None = None,
    content_type: str | None = None,
    ip: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Observation:
    """Bir URL'den endpoint gözlemi. Geçersiz URL → InvalidTargetError."""
    n = normalize_url(url)
    redirect_key: str | None = None
    if redirect:
        try:
            redirect_key = normalize_url(urljoin(n.key, redirect)).key
        except InvalidTargetError:
            redirect_key = clip(redirect)
    attrs: dict[str, Any] = {
        "url": n.key,
        "scheme": n.scheme,
        "host": n.host,
        "port": n.port,
        "path": n.path,
        "params": sorted(n.params),
        "status_code": status,
        "content_length": length,
        "title": clip(title),
        "redirect_to": redirect_key,
        "content_type": clip(content_type, 128),
        "ip": ip,
    }
    if extra:
        attrs.update(extra)
    return Observation(OBS_ENDPOINT, n.key, attrs, locator, parser_id)


def technology_observation(
    url_key: str,
    raw_name: str,
    version: str | None,
    parser_id: str,
    locator: str,
    *,
    category: str | None = None,
) -> Observation | None:
    name = normalize_technology(raw_name)
    if not name:
        return None
    return Observation(
        OBS_TECHNOLOGY,
        technology_key(url_key, name),
        {
            "url": url_key,
            "name": name,
            "raw_name": clip(raw_name, 128),
            "version": clean_version(version),
            "category": category,
        },
        locator,
        parser_id,
    )


def iter_jsonl(path: Path) -> Iterator[tuple[int, Any | None, str | None]]:
    """(satır no, nesne | None, hata | None). Satır başına boyut sınırı uygulanır."""
    with path.open("rb") as fh:
        for lineno, raw in enumerate(fh, start=1):
            if len(raw) > MAX_LINE_BYTES:
                yield lineno, None, "satır çok uzun"
                continue
            line = raw.strip()
            if not line:
                continue
            try:
                yield lineno, json.loads(line), None
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                yield lineno, None, str(exc)


def load_json(path: Path) -> Any:
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("JSON dosyası çok büyük")
    return json.loads(path.read_bytes())
