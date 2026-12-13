"""Gözlem: "X aracı, Y zamanında, Z komutuyla, W hakkında şunu söyledi." (spec 7.1)"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

OBS_SCANINFO = "scaninfo"
OBS_HOST = "host"
OBS_HOSTNAME = "hostname"
OBS_SERVICE = "service"
OBS_OS_GUESS = "os_guess"
OBS_SCRIPT = "script"


@dataclass(frozen=True)
class Observation:
    type: str
    subject_key: str
    attributes: dict[str, Any]
    locator: str  # ham dosya içindeki konum (XML yolu, JSONL satırı)
    parser_id: str  # "nmap_xml@1"
    observed_at: datetime | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "subject_key": self.subject_key,
            "attributes": self.attributes,
            "locator": self.locator,
            "parser_id": self.parser_id,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
        }


def service_key(ip: str, transport: str, port: int) -> str:
    return f"{ip}:{transport}/{port}"


OBS_ENDPOINT = "endpoint"
# DNS yanıtı (DNSx): subject = sorgulanan ad; a/aaaa/cname/rcode/wildcard nitelikleri
OBS_DNS = "dns_resolution"
OBS_TECHNOLOGY = "technology"
# Aracın doğrudan raporladığı bulgu (ör. Nuclei şablon eşleşmesi; Faz 6 plugin'leri).
# Nitelikler: type, title, severity, location, signal, source_id, url?, description?,
# references?, tags? — kural dosyasından değil aracın kendisinden gelir.
OBS_FINDING = "finding"


def technology_key(url: str, name: str) -> str:
    return f"{url}#{name}"
