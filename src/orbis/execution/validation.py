"""Hedef ve argüman doğrulama (T1, T2)."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from pathlib import Path

from orbis.core.exceptions import InputError, InvalidTargetError
from orbis.i18n import _
from orbis.normalize import Target, classify_target, reject_port_in_target

# Shell meta karakterleri: shell kullanılmasa bile hedeflerde anlamsızdır ve
# bir enjeksiyon girişimine işaret eder.
_SHELL_META = re.compile(r"[;&|`$<>(){}\[\]\\'\"\s*?!#~^]")


def validate_target(value: str) -> Target:
    if not isinstance(value, str) or not value:
        raise InvalidTargetError(_("Boş hedef."))
    if value.startswith("["):  # [IPv6]:port — köşeli ayraç aşağıda meta karakter sayılır
        reject_port_in_target(value)
    # URL'lerde [ ] (IPv6) ve ? # olabilir; normalize_url bunları ayrıştırır.
    probe = value if "://" not in value else value.split("://", 1)[1].split("/", 1)[0]
    if "://" not in value and _SHELL_META.search(probe):
        raise InvalidTargetError(
            _("Hedef izin verilmeyen karakter içeriyor: {value!r}").format(value=value),
            why=_("Shell meta karakterleri bir hedefte geçerli değildir (T2)."),
        )
    if "://" in value and re.search(r"[;&|`$<>\s'\"\\]", value):
        raise InvalidTargetError(
            _("URL izin verilmeyen karakter içeriyor: {value!r}").format(value=value)
        )
    return classify_target(value)


def validate_targets(values: Iterable[str]) -> tuple[Target, ...]:
    targets = tuple(validate_target(v) for v in values)
    if not targets:
        raise InvalidTargetError(_("En az bir hedef gerekli."))
    seen: set[str] = set()
    out: list[Target] = []
    for t in targets:
        if t.value not in seen:
            seen.add(t.value)
            out.append(t)
    return tuple(out)


def validate_raw_args(
    raw: Iterable[str],
    forbidden: Iterable[str],
    *,
    attached_short: bool = True,
    known: Iterable[str] = (),
) -> tuple[str, ...]:
    """Advanced Mode ham argümanları: platformun yönettiği, dosya okuyup yazan ya da hedef
    dışına istek gönderen bayraklar yasak (araç manifestindeki liste).

    ``known``: aracın izinli seçenek yazımları (KB). getopt tarzında yasak bir uzun seçeneğin
    öneki olan ama aracın kendi seçeneği olan adlar (``--exclude``) yalnızca bununla ayrılır."""
    forbidden_set = set(forbidden)
    known_names = frozenset(_flag_name(k) for k in known)
    out: list[str] = []
    for token in raw:
        if "\x00" in token:
            raise InputError(_("Ham argümanda NUL baytı."))
        if any(_matches_flag(token, f, attached_short, known_names) for f in forbidden_set):
            raise InputError(
                _("Bu bayrak ham argüman olarak kullanılamaz: {token!r}").format(token=token),
                why=_(
                    "Bu bayrak dosya okur ya da yazar, hedef dışındaki hostlara istek gönderir "
                    "veya platformun yönettiği bir ayarı değiştirir (T1, T4, kapsam)."
                ),
                fix=_("Bayrağın açıklaması: orbis kb param <araç> <bayrak>"),
            )
        out.append(token)
    return tuple(out)


def _flag_name(token: str) -> str:
    """Baştaki tireler ve ``=değer`` olmadan bayrak adı: ``--x=1`` → ``x``."""
    return token.lstrip("-").split("=", 1)[0]


def _matches_flag(
    token: str, flag: str, attached_short: bool = True, known: frozenset[str] = frozenset()
) -> bool:
    if token == flag or token.startswith(flag + "="):
        return True
    if not attached_short:
        # Go tarzı araçlar (ffuf, httpx, dnsx: Go `flag`/goflags) ve gobuster'ın CLI kütüphanesi
        # tek ve çift tireyi aynı sayar: `-x` = `--x`, `--output` = `-output`. Ad, tire sayısından
        # bağımsız karşılaştırılır. Önek eşleşmesi yok: bu araçlar kısaltma kabul etmez ve tek
        # tireli uzun bayrakları (-rate, -recursion) yanlış pozitife düşerdi.
        return (
            token.startswith("-")
            and not token.startswith("---")
            and _flag_name(token) == _flag_name(flag)
            and _flag_name(token) != ""
        )
    # getopt tarzı kısa bayraklar değeri bitişik alabilir: -oX/tmp/x, -iLhosts.txt
    if not flag.startswith("--"):
        return token.startswith(flag) and not token.startswith("--")
    # Uzun seçenek. getopt_long (nmap: getopt_long_only) ve Ruby GetoptLong (whatweb) uzun
    # seçeneğin tek anlamlı **önekini** kabul eder (--datad = --datadir); nmap tek tireyle de
    # (-datadir). Bu yüzden en az iki karakterlik ad, yasak uzun seçeneğin öneki ise yasaktır;
    # aracın kendi izinli seçeneği olan adlar (``known``: --exclude, --cookie) hariç: tam ad
    # eşleşmesi önekten önce gelir. Tek harfli adlar her zaman kısa seçenektir (-v, -c).
    if not token.startswith("-") or token.startswith("---"):
        return False
    name = _flag_name(token)
    return len(name) >= 2 and name not in known and flag[2:].startswith(name)


MAX_WORDLIST_BYTES = 1024 * 1024 * 1024
_FORBIDDEN_ROOTS = ("/dev", "/proc", "/sys")


def validate_wordlist(value: str) -> str:
    """Wordlist okunabilir, normal bir dosya olmalı (T4). Mutlak, çözümlenmiş yol döner."""
    try:
        path = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise InputError(
            _("Wordlist dosyası bulunamadı."),
            code="E1002",
            why=_("{value} okunamadı.").format(value=value),
            fix=_("SecLists'i kurun veya: orbis config set wordlists.web.standard <yol>"),
        ) from exc
    if str(path).startswith(_FORBIDDEN_ROOTS) or not path.is_file():
        raise InputError(
            _("Wordlist normal bir dosya olmalı: {path}").format(path=path), code="E1002"
        )
    if not os.access(path, os.R_OK):
        raise InputError(_("Wordlist okunamıyor: {path}").format(path=path), code="E1002")
    if path.stat().st_size > MAX_WORDLIST_BYTES:
        raise InputError(_("Wordlist çok büyük (>1 GiB): {path}").format(path=path), code="E1002")
    return str(path)


def validate_resolver(value: str) -> str:
    """DNS çözücü: ``ip`` veya ``ip:port`` (IPv6 için ``[ip]:port``). Ad kabul edilmez."""
    import ipaddress  # noqa: PLC0415

    v = value.strip()
    host, port = v, "53"
    if v.startswith("["):
        host, _sep, rest = v[1:].partition("]")
        if rest:
            if not rest.startswith(":"):
                raise InputError(_("Geçersiz çözücü: {value!r}").format(value=value))
            port = rest[1:]
    elif v.count(":") == 1:
        host, port = v.split(":")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as exc:
        raise InputError(
            _("Geçersiz çözücü: {value!r}").format(value=value),
            fix=_("Örnek: 127.0.0.1:15353 veya [::1]:53"),
        ) from exc
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise InputError(_("Geçersiz çözücü portu: {value!r}").format(value=value))
    return f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}"
