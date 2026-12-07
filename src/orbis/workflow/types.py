"""Workflow veri tipleri ve uyumluluk tablosu (spec 11.3: ``consumes``/``produces``).

Tip adları adaptör manifestlerindeki ``consumes``/``produces`` sözcükleridir. Statik kontrol
yalnızca "bu adımın girdisi, bağlı olduğu adımın ürettiği tiplerle beslenebilir mi?" sorusunu
yanıtlar; öğenin gerçekten uygun olup olmadığı (ör. servis HTTP mi) çalışma anında
``builtin/select`` filtresinin işidir.
"""

from __future__ import annotations

# Bir tüketici tipi, hangi üretici tiplerden beslenebilir?
#   web_service  ← servis (öğe ``url`` alanı taşır), endpoint, doğrudan web_service
#   network_target ← host, hostname, doğrudan network_target (IP/CIDR/ad)
ACCEPTS: dict[str, frozenset[str]] = {
    "network_target": frozenset({"network_target", "host", "hostname"}),
    "web_service": frozenset({"web_service", "service", "endpoint", "url"}),
    "hostname": frozenset({"hostname"}),
}

# Workflow girdi tipleri
INPUT_TYPES = frozenset({"network_target", "url", "hostname", "profile", "string"})
# Girdi tipinin besleyebildiği tüketici tipleri (``${inputs.x}`` bir hedef alanında)
INPUT_FEEDS: dict[str, frozenset[str]] = {
    "network_target": frozenset({"network_target"}),
    "url": frozenset({"web_service", "network_target"}),
    "hostname": frozenset({"hostname", "network_target"}),
}

# ``builtin/select`` ile seçilebilen varlıklar ve filtrelenebilir alanları
SELECTABLE_FIELDS: dict[str, frozenset[str]] = {
    "service": frozenset({"ip", "transport", "port", "state", "name", "product", "version", "url"}),
    "endpoint": frozenset({"url", "path", "status_code", "content_length", "title", "scheme"}),
    "technology": frozenset({"url", "name", "version", "category"}),
    "host": frozenset({"ip", "state"}),
    "hostname": frozenset({"name", "apex", "wildcard"}),
}
# ``entity`` verilmezse, kaynak adımın ürettiği tiplerden bu sıradaki ilki seçilir
SELECT_DEFAULT_ORDER = ("service", "endpoint", "technology", "hostname", "host")

# Hedefi taşıyan ``with`` alanları (adaptörün ``consumes`` tipine karşı kontrol edilir)
TARGET_FIELDS = frozenset({"targets", "target", "url"})


def accepts(consumer: str, produced: str) -> bool:
    return produced in ACCEPTS.get(consumer, frozenset({consumer}))


def any_accepts(consumers: list[str] | tuple[str, ...], produced: str) -> bool:
    return any(accepts(c, produced) for c in consumers)
