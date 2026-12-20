# Plugin'ler: kurulum, güven, doğrulama

English: [Plugins](en/plugins.md)

orbis'e yeni araç adaptörleri Python paketleriyle eklenir (`orbis.plugins` entry point grubu,
spec 6.5). Bu sayfa **kullanıcı** tarafını anlatır; plugin yazmak için
[plugin rehberi](plugin-guide/README.md).

> ⚠ **Python plugin'leri platformla aynı süreçte ve aynı yetkide çalışır.** Bir plugin
> dosyalarınızı okuyabilir, ağa çıkabilir, süreç başlatabilir; orbis bunu engellemez. Güven
> seviyeleri bir **onay kapısıdır**, sandbox değildir (T5). Yalnızca güvendiğiniz paketleri
> onaylayın. Gerçek izolasyon Faz 6'da araştırıldı, v1.1'e planlandı (ADR-010, ADR-011).

## Güven seviyeleri

Seviye plugin'in **nereden** yüklendiğine göre belirlenir; manifestteki `trust:` beyanı harici
plugin'lerde yok sayılır (bir plugin kendini `core` veya `verified` ilan edemez).

| Seviye | Kaynak | Yükleme |
|---|---|---|
| `core` | orbis paketinin kendisi | Her zaman |
| `verified` | Bakımcıların incelediği dağıtım + sürüm (orbis ile gelen salt okunur kayıt) | `orbis plugin install` ile tek onaydan sonra |
| `community` | Diğer tüm kurulu plugin paketleri | Açık uyarı ve `orbis plugin install` onayından sonra |
| `local` | Geliştirilen bir dizin | Yalnızca `orbis plugin dev <dizin>` ile; her yüklemede uyarı |

**Onaylanmamış bir plugin'in kodu hiç içe aktarılmaz.** `plugin list` ve `doctor` onu
`onay bekliyor` olarak gösterir. Onay dağıtım adı **ve sürümüyle** kaydedilir
(`~/.config/orbis/config.toml`, `plugins.acknowledged.*`); paket güncellenince onay yeniden
istenir. `verified` için orbis kurulu dosyaların özetini kayıtla karşılaştırır (ADR-012);
uyuşmazsa plugin `community` sayılır.

## Komutlar

```bash
uv pip install orbis-ornek-plugin          # paketi kendiniz kurarsınız; orbis indirmez
orbis plugin list                          # kimlik, sürüm, kaynak, güven, plugin_api, sağlık, durum
orbis plugin install orbis-ornek-plugin    # uyarıyı gösterir, onay ister, sonra yükler
orbis plugin revoke orbis-ornek-plugin     # onayı geri al: kodu bir daha yüklenmez

orbis plugin validate ./my-plugin          # manifest + pyproject (kod çalıştırılmaz)
orbis plugin dev ./my-plugin               # geliştirici modu (local); kapatmak: --off
orbis plugin test ./my-plugin              # SDK sözleşme testleri (aşağıda); araç çalışmaz
```

`orbis plugin install` yalnızca pip/uv ile **zaten kurulu** paketleri keşfeder; kurulu değilse
`E2008` ve kurulum komutu gösterilir.

## Hata kodları

| Kod | Anlam |
|---|---|
| `E2003` | Manifest şemaya uymuyor (bilinmeyen alan, yasak bayrak, yol içeren `executable` …) |
| `E2005` | `plugin_api` eksik, geçersiz veya desteklenmiyor; şemadan **önce** denetlenir |
| `E2006` | Kimlik çakışması: iki plugin aynı kimlik, ya da bir çekirdek adaptörün kimliği |
| `E2007` | Plugin yüklenemedi veya Adapter sözleşmesini karşılamıyor |
| `E2008` | `plugin install`: paket kurulu değil veya orbis plugin'i değil |
| `E2009` | Çekirdek, plugin'in kurduğu komutu reddetti (ADR-013, aşağıda) |

Bir plugin'in hatası yalnızca o plugin'i etkiler; platform ve diğer plugin'ler çalışmaya devam
eder. Ayrıntı: `orbis kb error E2005`.

## `plugin_api` sürümü

Plugin API sürümü (`plugin_api: "1"`) platform sürümünden bağımsızdır: orbis 0.6, 0.7 … olurken
plugin sözleşmesi değişmediği sürece `1` kalır. Bir sürüm kaldırılmadan önce en az bir küçük
platform sürümü boyunca uyarı verilir (spec 18.5).

**`plugin_api` "1" "host'a hazır"dır:** plugin kodu ayrı bir süreçte çalıştırılabilir (ADR-010,
v1.1'de). Bu yüzden:

- `build()`'in girdisi (`ScanRequest`) ve çıktısı (`CommandSpec`), `parse()`'ın gözlemleri JSON'a
  gidip aynen geri gelebilmelidir: tuple yerine liste, `datetime` yerine ISO metin, küme yok
  (SDK015).
- **Sağlık denetimi ağ bağlantısı kurmaz:** `orbis doctor`'un ve önerilerin çalıştırdığı sürüm
  sorgusu hiçbir dış adrese bağlantı denemez. Sürüm sorgusunda ağa çıkan araçlar
  `tool.go_module` (sürüm ikiliden okunur, araç çalıştırılmaz) ya da `tool.version_probe_offline`
  kullanır ([rehber](plugin-guide/02-manifest.md)).
- **Parser sürümleri birlikte yaşar** (replay, [replay.md](replay.md)): parser'ın davranışını
  değiştiren bir sürüm yeni bir `version` ile gelir; eski sürüm en az bir küçük plugin sürümü
  boyunca `parsers` listesinde kalır. Böylece saklanan ham çıktı eski ve yeni sürümle
  karşılaştırılabilir.
- Plugin, çağrılar arasında paylaşılan süreç durumuna (modül düzeyi önbellek, çekirdek nesneleri)
  güvenmemelidir.
- Çekirdek, plugin çıktısını güvenilmez veri olarak yeniden doğrular (ADR-013): kapsam kararı
  olmayan hedef, düşürülmüş risk, girdi/çıktı dosyası bayrağı, yol değiştiren ortam değişkeni
  ya da sınırı aşan gözlem kabul edilmez (`E2009`; gözlemler için uyarı ve `PARTIAL`).

## Manifest şeması

JSON Schema (draft 2020-12): [schemas/plugin-manifest-v1.json](schemas/plugin-manifest-v1.json).
Pydantic modelinden üretilir ve testte modelle karşılaştırılır. Ek kurallar (şemanın ötesinde):
`plugin_api` desteklenen sürümlerden biri olmalı; harici plugin'de `trust` beyanı yok sayılır.

## Plugin yazmak: `orbis.sdk`

Adım adım rehber ve şablon: [plugin-guide](plugin-guide/README.md), `templates/plugin/`.

Plugin'ler çekirdeğe **yalnızca `orbis.sdk` üzerinden** bağlanır. `orbis.core`, `orbis.storage`,
`orbis.adapters` gibi iç modüller sözleşme değildir, haber vermeden değişebilir; `orbis plugin
test` bunları içe aktaran plugin'i reddeder (SDK003). SDK sürümü `plugin_api` ile aynıdır
(`orbis.sdk.SDK_VERSION`): SDK'daki kırıcı değişiklik yeni bir `plugin_api` demektir.

| Ad | Ne işe yarar |
|---|---|
| `BaseAdapter` | Manifest güdümlü adaptör: hedef doğrulama, profil/ham argüman, yasak bayraklar, risk, zaman aşımı, çıktı argümanı, açıklama (KB) ve coverage hazır |
| `BaseParser` | Parser tabanı: `observation()`, `jsonl()` (bozuk satır → uyarı + `PARTIAL`), `json()` (boyut sınırlı) |
| `CommandSpec`, `ScanRequest`, `CoverageClaim`, `OutputFile` | Adaptör sözleşmesinin veri tipleri |
| `ParseContext`, `ParseResult`, `ParseStatus`, `Observation`, `OBS_*` | Parser sözleşmesi |
| `endpoint_observation`, `technology_observation`, `service_key`, `technology_key`, `as_int`, `clip` | Gözlem kurucuları ve yardımcılar |
| `hostname_observation` | Keşfedilen ad; IP'siz (pasif kaynak) ad envanterde **aday** olur, taramaya girdi olmaz |
| `finding_observation`, `SEVERITIES`, `SIGNALS` | Aracın doğrudan raporladığı bulgu (tür, başlık, önem derecesi araçtan; `direct` sinyal → `firm`) |
| `Target`, `TargetKind`, `classify_target`, `normalize_*` | Hedef sınıflama ve normalleştirme |
| `InputError`, `InvalidTargetError`, `OrbisError`, `Risk`, `TestType` | Hatalar ve sabitler |

### Dizin düzeni

```text
my-plugin/
  pyproject.toml                      [project.entry-points."orbis.plugins"] mytool = "pkg.adapter:MyAdapter"
  src/pkg/adapter.py                  class MyAdapter(BaseAdapter)
  src/pkg/parser.py                   class MyParser(BaseParser)
  src/pkg/manifest.yaml               adapter.py ile aynı dizinde (varsayılan)
  src/pkg/knowledge/tool.yaml         araç açıklaması
  src/pkg/knowledge/params/*.yaml     argv'deki her seçenek için bir girdi (token, summary, takes_value)
  tests/fixtures/<araç sürümü>/<ad>.<uzantı>   gerçek veya sentetik ham çıktı
  tests/fixtures/<araç sürümü>/<ad>.meta.yaml  tool_version, argv, source
  tests/golden/<parser@sürüm>/<araç sürümü>/<ad>.json   parser çıktısı (--update-golden üretir)
```

Çalışan bir örnek: [tests/fixtures/plugins/orbis-sdk-whatweb](../tests/fixtures/plugins/orbis-sdk-whatweb)
(WhatWeb: 15 satırlık adaptör ve kendi parser'ı; çekirdekte değişiklik gerektirmez).

```python
from orbis.sdk import BaseAdapter, ScanRequest, Target
from .parser import MyParser


class MyAdapter(BaseAdapter):
    id = "mytool"  # manifest.id ile aynı
    parsers = (MyParser(),)  # manifestteki output.primary.parser buradan çözülür
    target_flag = None  # None: hedefler "--" sonrasında; ya da "-u" gibi bir bayrak

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        return ["--no-color"]  # araca özgü sabit bayraklar
```

`build()` argv'yi şu sırayla kurar: araç, profil argümanları, ham argümanlar, `tool_args()`,
çıktı argümanı (`output.primary.argv_template`), hedefler (`target_args()`). Farklı bir düzen
gerekiyorsa `build()` geçersiz kılınabilir; sözleşme testleri yine geçmelidir.

### Sözleşme testleri

```bash
orbis plugin test ./my-plugin                   # insan okunur; başarısızlıkta çıkış kodu 1
orbis --json plugin test ./my-plugin            # makine okunur
orbis plugin test ./my-plugin --update-golden   # golden'ları parser çıktısıyla yeniden yaz
orbis plugin test ./my-plugin --verified        # verified kriterleri: uyarılar da başarısızlık
pytest -p orbis.sdk.pytest_plugin               # plugin deposunda: her kural ayrı bir test
```

| Kural | Denetim |
|---|---|
| SDK001 | `pyproject.toml`'da `orbis.plugins` entry point'i |
| SDK002 | Manifest geçerli, `plugin_api` destekleniyor |
| SDK003 | Kaynak yalnızca `orbis.sdk` içe aktarıyor (AST) |
| SDK004 | Entry point yükleniyor; Adapter sözleşmesi; `id` = `manifest.id` |
| SDK005 | `build()` saf: aynı istek → aynı argv; süreç, ağ, çalışma dizinine yazma yok |
| SDK006 | Shell yok: `argv[0]` manifestteki araç; `sh -c`, `env` yok |
| SDK007 | `-` ile başlayan ve kabuk meta karakterli hedefler `InputError` ile reddediliyor (T1) |
| SDK008 | `forbidden_raw_flags` beyan edilmiş, ham argümanda reddediliyor, profillerde yok |
| SDK009 | Hedefler `--` sonrasında ya da `target_flag` değeri olarak |
| SDK010 | Coverage beyanı var, her hedef için talep üretiliyor |
| SDK011 | KB'de `tool.yaml` ve argv'deki her seçenek için girdi |
| SDK012 | Birincil parser plugin'in `parsers` listesinde (veya bir çekirdek parser) |
| SDK013 | Fixture'lar ve `meta.yaml` (`tool_version`); tek araç sürümü uyarıdır — `verified` için en az iki (18.4) |
| SDK014 | Her fixture'ın golden'ı var ve parser çıktısı onunla aynı |
| SDK015 | "Host'a hazır": her profilin `CommandSpec`'i ve her fixture'ın gözlemleri JSON'a gidip aynen geri geliyor (`orbis.plugins.wire`) |

Testler aracı **çalıştırmaz** ve ağa çıkmaz; örnek hedefler belgeleme aralıklarındandır
(192.0.2.0/24, `app.example.com`). Plugin kodu ise içe aktarılır: güvenmediğiniz bir plugin'i
`plugin test` ile denetlemek, onu çalıştırmak demektir.

## Topluluk adaptörleri

Depoda ama çekirdek paketin dışında, ayrı dağıtımlar olarak (yalnızca `orbis.sdk`):

| Paket | Araç | Davranış |
|---|---|---|
| [`plugins/orbis-subfinder`](../plugins/orbis-subfinder/README.md) | Subfinder | PASİF; bulunan adlar kapsam **adayı**, taramaya girdi olmaz |
| [`plugins/orbis-nuclei`](../plugins/orbis-nuclei/README.md) | Nuclei | Risk şablon etiketlerinden; müdahaleci etiketler → MÜDAHALECİ + güçlü onay |

Kurulum: `pip install ./plugins/orbis-nuclei` ve `orbis plugin install orbis-nuclei`. Plugin
değişiklikleri çekirdeğe dokunamaz: CI'daki `plugin-isolation` işi, aynı PR'da `plugins/` ve
`src/orbis/` birlikte değişirse başarısız olur; çekirdek eki ayrı bir PR'dır.
