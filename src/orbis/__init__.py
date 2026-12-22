"""orbis — modüler siber güvenlik keşif ve orkestrasyon platformu."""

__version__ = "1.0.0rc3"
# Plugin API sürümü platformdan bağımsızdır: orbis.plugins.api.PLUGIN_API


def __getattr__(name: str) -> str:
    # Geriye uyumluluk: harici plugin'ler ``from orbis import PLUGIN_API`` kullanabilir.
    if name == "PLUGIN_API":
        from orbis.plugins.api import PLUGIN_API  # noqa: PLC0415 — döngüsüz, tembel

        return PLUGIN_API
    raise AttributeError(name)
