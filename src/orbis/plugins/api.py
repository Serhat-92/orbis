"""Plugin API sürümü (spec 6.5, 18.5).

Plugin API sürümü platform sürümünden **bağımsızdır**: platform 0.6, 0.7 … olurken plugin
sözleşmesi değişmediği sürece ``PLUGIN_API`` aynı kalır. Bir sürüm kaldırılmadan önce en az bir
küçük platform sürümü boyunca ``DEPRECATED_APIS`` içinde uyarı verir (18.5).

Sürüm kontrolü manifest ayrıştırılmadan **önce** yapılır: uyumsuz bir plugin'in hatası, şema
hatalarının arasında kaybolmadan tek ve açık bir kodla (E2005) bildirilir.
"""

from __future__ import annotations

import re

from orbis.core.exceptions import PluginApiError
from orbis.i18n import _

PLUGIN_API = "1"
SUPPORTED_APIS: tuple[str, ...] = ("1",)
# sürüm → kaldırılacağı platform sürümü (ör. {"1": "0.8.0"}); boş: kullanımdan kalkan yok
DEPRECATED_APIS: dict[str, str] = {}

_VERSION_RE = re.compile(r"^[1-9][0-9]{0,3}$")


def check_plugin_api(value: object, plugin: str = "?") -> list[str]:
    """Uyumluysa uyarı listesi döner (kullanımdan kalkma), değilse E2005 yükseltir."""
    supported = ", ".join(SUPPORTED_APIS)
    if value is None or value == "":
        raise PluginApiError(
            _("{plugin}: manifestte plugin_api yok.").format(plugin=plugin),
            why=_("Her plugin hangi plugin API sürümüne göre yazıldığını beyan etmelidir."),
            fix=_('Manifeste ekleyin: plugin_api: "{api}"').format(api=PLUGIN_API),
        )
    text = str(value).strip()
    if not isinstance(value, str | int) or isinstance(value, bool) or not _VERSION_RE.match(text):
        raise PluginApiError(
            _("{plugin}: geçersiz plugin_api değeri: {value!r}").format(plugin=plugin, value=value),
            why=_('plugin_api bir tam sayı sürümüdür (ör. "1"); platform sürümü değildir.'),
            fix=_('Manifeste yazın: plugin_api: "{api}"').format(api=PLUGIN_API),
        )
    if text not in SUPPORTED_APIS:
        newer = int(text) > max(int(v) for v in SUPPORTED_APIS)
        raise PluginApiError(
            _(
                "{plugin}: uyumsuz plugin_api {value!r}; bu platform {supported} destekliyor."
            ).format(plugin=plugin, value=text, supported=supported),
            why=_("Plugin daha yeni bir orbis için yazılmış.")
            if newer
            else _("Plugin artık desteklenmeyen eski bir plugin API sürümü için yazılmış."),
            fix=_("orbis'i güncelleyin veya plugin'in bu orbis ile uyumlu sürümünü kurun.")
            if newer
            else _("Plugin'in güncel sürümünü kurun veya geliştiricisine bildirin."),
        )
    removal = DEPRECATED_APIS.get(text)
    if removal:
        return [
            _(
                "plugin_api {value} kullanımdan kalkıyor; orbis {removal} ile kaldırılacak. "
                "Plugin'in güncel sürümüne geçin."
            ).format(value=text, removal=removal)
        ]
    return []
