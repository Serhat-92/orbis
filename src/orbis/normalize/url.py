from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from orbis.core.exceptions import InvalidTargetError
from orbis.i18n import _
from orbis.normalize.hostname import normalize_hostname
from orbis.normalize.ip import parse_ip

DEFAULT_PORTS = {"http": 80, "https": 443}
_UNRESERVED = re.compile(r"[A-Za-z0-9\-._~]")
_PCT = re.compile(r"%([0-9A-Fa-f]{2})")
_BAD_PATH_CHARS = re.compile(r"[\x00-\x20\x7f]")


@dataclass(frozen=True)
class NormalizedUrl:
    key: str  # endpoint doğal anahtarı (sorgu dizesi yok)
    scheme: str
    host: str
    port: int
    path: str
    params: frozenset[str]


def _normalize_pct(path: str) -> str:
    def repl(m: re.Match[str]) -> str:
        ch = chr(int(m.group(1), 16))
        return ch if _UNRESERVED.fullmatch(ch) else f"%{m.group(1).upper()}"

    return _PCT.sub(repl, path)


def _resolve_dots(path: str) -> str:
    if not path:
        return "/"
    trailing = path.endswith("/") or path.endswith("/.") or path.endswith("/..")
    resolved = posixpath.normpath(path)
    if resolved.startswith("//"):
        resolved = "/" + resolved.lstrip("/")
    if resolved == ".":
        resolved = "/"
    if trailing and not resolved.endswith("/"):
        resolved += "/"
    return resolved


def normalize_url(value: str) -> NormalizedUrl:
    """Spec 7.5 URL kuralları.

    ``HTTP://Example.com:80/a/./b/?id=1#x`` → ``http://example.com/a/b/`` + ``{id}``.
    Sondaki eğik çizgi korunur (``/admin`` ≠ ``/admin/``).
    """
    v = value.strip()
    if v != value or not v or _BAD_PATH_CHARS.search(v):
        raise InvalidTargetError(_("Geçersiz URL: {value!r}").format(value=value))
    try:
        parts = urlsplit(v)
        port = parts.port
    except ValueError as exc:
        raise InvalidTargetError(_("Geçersiz URL: {value!r}").format(value=value)) from exc

    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS:
        raise InvalidTargetError(
            _("Desteklenmeyen URL şeması: {value!r}").format(value=value),
            fix=_("Yalnızca http:// ve https:// desteklenir."),
        )
    if parts.username is not None or parts.password is not None:
        raise InvalidTargetError(
            _("URL içinde kimlik bilgisi kabul edilmez."),
            why=_("Kimlik bilgileri loglara ve raporlara sızar (T6)."),
        )
    raw_host = parts.hostname
    if not raw_host:
        raise InvalidTargetError(_("URL'de host yok: {value!r}").format(value=value))

    try:
        ip = parse_ip(raw_host)
    except InvalidTargetError:
        host = normalize_hostname(raw_host)
        host_fmt = host
    else:
        host = str(ip)
        host_fmt = f"[{host}]" if ip.version == 6 else host

    eff_port = port if port is not None else DEFAULT_PORTS[scheme]
    if not 1 <= eff_port <= 65535:
        raise InvalidTargetError(_("Geçersiz port: {value!r}").format(value=value))
    netloc = host_fmt if eff_port == DEFAULT_PORTS[scheme] else f"{host_fmt}:{eff_port}"

    path = _resolve_dots(_normalize_pct(parts.path))
    params = frozenset(k for k, _v in parse_qsl(parts.query, keep_blank_values=True))
    return NormalizedUrl(
        key=f"{scheme}://{netloc}{path}",
        scheme=scheme,
        host=host,
        port=eff_port,
        path=path,
        params=params,
    )
