# Plugin rehberi: orbis'e yeni bir araç eklemek

English: [README](../en/plugin-guide/README.md)

Bu rehber, orbis'in kaynak koduna dokunmadan yeni bir araç adaptörünü ayrı bir paket olarak
yazmayı anlatır. Plugin çekirdeğe yalnızca [`orbis.sdk`](../plugins.md#plugin-yazmak-orbissdk)
üzerinden bağlanır; sözleşmeyi `orbis plugin test` denetler.

| Bölüm | Konu |
|---|---|
| [01 — Başlangıç](01-baslangic.md) | Şablonu kopyala, adlandır, test et, kur, uçtan uca dene |
| [02 — Manifest](02-manifest.md) | `manifest.yaml` alanları, profiller, yasak bayraklar, risk |
| [03 — Adaptör](03-adaptor.md) | `BaseAdapter`, argv sırası, hedefler, `build()` kuralları |
| [04 — Parser](04-parser.md) | `BaseParser`, gözlemler, bozuk çıktı, sürümleme |
| [05 — Coverage](05-coverage.md) | Ne kontrol edildiğini beyan etmek |
| [06 — Knowledge Base](06-kb.md) | `tool.yaml` ve parametre açıklamaları |
| [07 — Test](07-test.md) | Sözleşme kuralları, fixture ve golden, gerçek çıktı yakalama |
| [08 — Yayın](08-yayin.md) | Paketleme, sürümleme, `plugin_api` uyumluluğu |
| [09 — Güven](09-guven.md) | Güven seviyeleri ve T5: plugin tam yetkili koddur |
| [10 — verified](10-verified.md) | Kabul kriterleri ve başvuru akışı |

Şablon: [`templates/plugin/`](../../templates/plugin/). Çalışan bir örnek:
[`tests/fixtures/plugins/orbis-sdk-whatweb`](../../tests/fixtures/plugins/orbis-sdk-whatweb).

> **Yalnızca yetkili hedefler.** Plugin'inizi lab ortamına veya yazılı izniniz olan
> sistemlere karşı deneyin. Rehberdeki uçtan uca örnek sahte bir araç kullanır ve ağa çıkmaz.
