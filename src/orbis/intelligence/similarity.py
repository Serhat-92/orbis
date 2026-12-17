"""Korelasyon Seviye 3: "bu iki kayıt aynı varlık olabilir" sezgisi (spec 8.2; Faz 7 dal 5).

Saf hesap: gözlemlerden aday çiftler üretir; veritabanına yazmaz, ağa dokunmaz, hiçbir şeyi
birleştirmez. Kullanıcı kararı ``CorrelationSuggestionService``'te kaydedilir.

**Eşik (yanlış pozitife karşı):** iki kayıt yalnızca **en az iki bağımsız güçlü işaret**
paylaşıyorsa önerilir. Zayıf işaretler tek başına hiçbir zaman öneri üretmez; yalnızca sıralamaya
katkı verir.

Güçlü işaretler (her biri bir tür; aynı türden iki değer iki işaret sayılmaz):

- ``tls``: TLS yaprak sertifikasının SHA-256 parmak izi (``tls_fingerprint_sha256``).
- ``body``: kök yolun (``/``) gövde özeti; yalnızca durum 200 ve gövde >= ``MIN_BODY_BYTES``.
  Kısa gövdeler (boş sayfa, varsayılan hata sayfası) ayırt edici değildir.
- ``favicon``: ``/favicon.ico`` özeti; parser yalnızca 200 + image/* + boyut sınırı içindeki
  yanıtlar için üretir (404/yönlendirme/HTML sayılmaz).

Bir güçlü değer çalışma alanında ``MAX_SHARED`` taneden fazla kayıtta görülüyorsa (joker
sertifika, varsayılan kurulum sayfası, çerçevenin hazır favicon'u) o değer **zayıfa düşer**.

Zayıf işaretler: başlık (``title``), ``Server`` başlığı (``webserver``), port kümesi.

Çiftler aynı türdendir (IP↔IP, ad↔ad; ``assets merge`` ile aynı kural). Aynı kayıt, zaten
birleştirilmiş çiftler ve kullanıcının reddettiği çiftler önerilmez (bu süzme servistedir).
"""

from __future__ import annotations

import ipaddress
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

STRONG = ("tls", "body", "favicon")
WEAK = ("title", "webserver", "ports")
MIN_STRONG = 2
MIN_BODY_BYTES = 256
MAX_SHARED = 2


@dataclass(frozen=True)
class Signal:
    kind: str
    value: str
    strength: str  # strong | weak
    note: str = ""

    def as_dict(self) -> dict[str, str]:
        out = {"kind": self.kind, "value": self.value, "strength": self.strength}
        if self.note:
            out["note"] = self.note
        return out


@dataclass(frozen=True)
class Candidate:
    entity_type: str
    a: str  # kayıt gösterimi (IP ya da ad); display_key(a) < display_key(b)
    b: str
    signals: tuple[Signal, ...]

    @property
    def strong(self) -> int:
        return len({s.kind for s in self.signals if s.strength == "strong"})

    @property
    def weak(self) -> int:
        return sum(1 for s in self.signals if s.strength == "weak")


@dataclass
class _Entity:
    values: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))


def display_key(value: str) -> tuple[int, int, int, str]:
    """Kayıtların gösterim sırası: IP'ler sayısal (önce IPv4), sonra adlar alfabetik."""
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return (1, 0, 0, value)
    return (0, ip.version, int(ip), value)


def _root(path: Any) -> bool:
    return path in ("", "/", None)


def entity_signals(endpoints: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, set[str]]]:
    """Uç nokta gözlemi öznitelikleri → kayıt (host) başına işaret değerleri."""
    out: dict[str, _Entity] = defaultdict(_Entity)
    for ep in endpoints:
        host = ep.get("host")
        if not isinstance(host, str) or not host:
            continue
        values = out[host].values
        if isinstance(fp := ep.get("tls_fingerprint_sha256"), str):
            values["tls"].add(fp)
        if isinstance(fav := ep.get("favicon_sha256"), str):
            values["favicon"].add(fav)
        body, length = ep.get("body_sha256"), ep.get("content_length")
        if (
            isinstance(body, str)
            and _root(ep.get("path"))
            and ep.get("status_code") == 200
            and isinstance(length, int)
            and length >= MIN_BODY_BYTES
        ):
            values["body"].add(body)
        if _root(ep.get("path")) and ep.get("status_code") == 200:
            if isinstance(title := ep.get("title"), str) and title.strip():
                values["title"].add(title.strip())
            if isinstance(server := ep.get("webserver"), str) and server.strip():
                values["webserver"].add(server.strip())
        if isinstance(port := ep.get("port"), int):
            values["ports"].add(str(port))
    return {h: dict(e.values) for h, e in out.items()}


def candidates(
    signals: Mapping[str, Mapping[str, set[str]]],
    entity_type: Mapping[str, str],
) -> list[Candidate]:
    """Eşiği geçen çiftler (en az ``MIN_STRONG`` farklı güçlü işaret türü), sıralı.

    ``entity_type``: kayıt → ``host`` | ``hostname``; listede olmayan kayıt (envanterde yok)
    önerilmez.
    """
    hosts = sorted((h for h in signals if h in entity_type), key=display_key)
    # Değer → onu taşıyan kayıtlar (yaygınlık: MAX_SHARED üstü zayıfa düşer)
    carriers: dict[tuple[str, str], set[str]] = defaultdict(set)
    for h in hosts:
        for kind in STRONG:
            for v in signals[h].get(kind, ()):
                carriers[(kind, v)].add(h)
    out: list[Candidate] = []
    for a, b in combinations(hosts, 2):
        if entity_type[a] != entity_type[b]:
            continue
        found: list[Signal] = []
        for kind in STRONG:
            for v in sorted(set(signals[a].get(kind, ())) & set(signals[b].get(kind, ()))):
                shared = len(carriers[(kind, v)])
                if shared > MAX_SHARED:
                    found.append(Signal(kind, v, "weak", f"{shared} kayıtta görülüyor"))
                else:
                    found.append(Signal(kind, v, "strong"))
        if len({s.kind for s in found if s.strength == "strong"}) < MIN_STRONG:
            continue
        for kind in ("title", "webserver"):
            for v in sorted(set(signals[a].get(kind, ())) & set(signals[b].get(kind, ()))):
                found.append(Signal(kind, v, "weak"))
        pa, pb = signals[a].get("ports", set()), signals[b].get("ports", set())
        if pa and pa == pb:
            found.append(Signal("ports", ",".join(sorted(pa, key=int)), "weak"))
        out.append(Candidate(entity_type[a], a, b, tuple(found)))
    out.sort(key=lambda c: (-c.strong, -c.weak, display_key(c.a), display_key(c.b)))
    return out
