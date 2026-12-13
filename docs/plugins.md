# Plugin'ler: kurulum, güven, doğrulama

orbis'e yeni araç adaptörleri Python paketleriyle eklenir (`orbis.plugins` entry point grubu,
spec 6.5). Plugin yazma rehberi ve SDK Faz 6'nın sonraki dallarında gelir
([plan](plans/faz-6.md)); bu sayfa **kullanıcı** tarafını anlatır.

> ⚠ **Python plugin'leri platformla aynı süreçte ve aynı yetkide çalışır.** Bir plugin
> dosyalarınızı okuyabilir, ağa çıkabilir, süreç başlatabilir; orbis bunu engellemez. Güven
> seviyeleri bir **onay kapısıdır**, sandbox değildir (T5). Yalnızca güvendiğiniz paketleri
> onaylayın. Gerçek izolasyon Faz 6'nın araştırma konusudur.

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
istenir. `verified` kaydı şimdilik yalnızca meta veridir; imza doğrulaması yoktur.

## Komutlar

```bash
uv pip install orbis-ornek-plugin          # paketi kendiniz kurarsınız; orbis indirmez
orbis plugin list                          # kimlik, sürüm, kaynak, güven, plugin_api, sağlık, durum
orbis plugin install orbis-ornek-plugin    # uyarıyı gösterir, onay ister, sonra yükler
orbis plugin revoke orbis-ornek-plugin     # onayı geri al: kodu bir daha yüklenmez

orbis plugin validate ./my-plugin          # manifest + pyproject (kod çalıştırılmaz)
orbis plugin dev ./my-plugin               # geliştirici modu (local); kapatmak: --off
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

Bir plugin'in hatası yalnızca o plugin'i etkiler; platform ve diğer plugin'ler çalışmaya devam
eder. Ayrıntı: `orbis kb error E2005`.

## `plugin_api` sürümü

Plugin API sürümü (`plugin_api: "1"`) platform sürümünden bağımsızdır: orbis 0.6, 0.7 … olurken
plugin sözleşmesi değişmediği sürece `1` kalır. Bir sürüm kaldırılmadan önce en az bir küçük
platform sürümü boyunca uyarı verilir (spec 18.5).

## Manifest şeması

JSON Schema (draft 2020-12): [schemas/plugin-manifest-v1.json](schemas/plugin-manifest-v1.json).
Pydantic modelinden üretilir ve testte modelle karşılaştırılır. Ek kurallar (şemanın ötesinde):
`plugin_api` desteklenen sürümlerden biri olmalı; harici plugin'de `trust` beyanı yok sayılır.
