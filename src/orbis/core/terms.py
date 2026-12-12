"""Tek seferlik yetkili kullanım beyanı (spec 13.4). CLI ve TUI aynı işareti kullanır."""

from __future__ import annotations

from orbis.core.models.ids import utcnow
from orbis.i18n import N_
from orbis.workspace.layout import config_root

# Markup'sız kaynak metin; CLI kalın vurguyu kendisi ekler, TUI düz metin basar.
NOTICE = N_(
    "orbis yalnızca yetkili hedeflerde (kendi sistemleriniz, yazılı izinli testler, "
    "laboratuvar ve CTF ortamları) kullanılmalıdır.\n"
    "Kapsam yöneticisi bir korkuluktur; yasal izin belgesi değildir. Yetkisiz tarama birçok "
    "ülkede (Türkiye'de TCK md. 243-245) suçtur."
)
DECLARATION = N_("Yalnızca yetkili hedeflerde kullanacağımı beyan ediyorum")


def accepted() -> bool:
    return (config_root() / "terms_accepted").is_file()


def record_acceptance(via: str) -> None:
    marker = config_root() / "terms_accepted"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{utcnow().isoformat()} {via}\n", encoding="utf-8")
