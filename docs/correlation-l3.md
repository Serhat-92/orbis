# Korelasyon Seviye 3: "bu iki kayıt aynı varlık olabilir"

Spec 8.2'nin üçüncü seviyesi sezgiseldir: iki farklı IP (ya da ad), aynı uygulamayı sunduklarını
düşündüren işaretler paylaşıyorsa orbis bunu **öneri** olarak gösterir. Öneri hiçbir zaman
kendiliğinden birleştirme yapmaz; karar kullanıcınındır ve kaydedilir.

```bash
orbis scan web https://192.0.2.10/ https://192.0.2.20/ --tool httpx --favicon --yes
orbis assets suggestions                              # açık öneriler (--json, --state)
orbis assets suggestions accept S-0001 [--canonical 192.0.2.10] [--note …]
orbis assets suggestions reject S-0001 [--note …]
```

TUI'de öneriler **Varlıklar** ağacının sonunda "Olası aynı varlıklar" altında (≈) listelenir.
Seçilen önerinin işaretleri ayrıntı panelinde görünür. Karar CLI'dan verilir; TUI birleştirme
yapmaz.

## İşaretler

İşaretler httpx gözlemlerinden gelir (`httpx_jsonl@2`). Alan adları, lab'a karşı yakalanmış
gerçek httpx v1.13.0 çıktısından alınmıştır (`tests/fixtures/httpx/1.13/l3.jsonl`).

| İşaret | Kaynak | Güç |
|---|---|---|
| `tls`: yaprak sertifikanın SHA-256 parmak izi | `-tls-grab`: yalnızca hedefle TLS el sıkışması | güçlü |
| `body`: kök sayfa (`/`) gövdesinin SHA-256 özeti | `-hash sha256`: aynı yanıttan, ek istek yok | güçlü, yalnızca durum 200 ve gövde ≥ 256 bayt ise |
| `favicon`: `/favicon.ico` gövdesinin SHA-256 özeti | `--favicon`: aynı kökende ayrı hedef URL | güçlü, yalnızca durum 200 + `image/*` + 0 < boyut ≤ 100 KiB ise |
| `title`: sayfa başlığı | httpx | zayıf |
| `webserver`: `Server` başlığı | httpx | zayıf |
| `ports`: kaydın web port kümesi | httpx | zayıf |

## Eşik (yanlış pozitife karşı)

İki kayıt yalnızca **en az iki bağımsız güçlü işaret** paylaşıyorsa önerilir. "Bağımsız", farklı
türden demektir: aynı türden iki değer (ör. iki ortak sertifika) tek işaret sayılır.

- **Gövde özeti tek başına yetmez.** Aynı yazılımın varsayılan sayfası, boş bir sayfa ya da
  standart bir hata sayfası farklı kurumların sunucularında birebir aynıdır. 256 bayttan kısa
  gövdeler ve 200 dışı yanıtlar (404, 403, yönlendirme) hiç sayılmaz.
- **Zayıf işaretler hiçbir zaman öneri üretmez.** Başlık, `Server` başlığı ve port kümesi aynı
  ürünün her kurulumunda aynıdır; yalnızca sıralamaya katkı verir.
- **Favicon yalnızca gerçek bir ikonsa sayılır.** 404, yönlendirme ya da HTML gövdesi favicon
  sinyali değildir. Farklı uygulamaların aynı (varsayılan) 404 sayfası aynı özete düşer ve
  yanlış pozitif üretirdi (negatif test: `tests/unit/test_httpx_v2.py`,
  `tests/unit/test_correlation_l3.py`). httpx yanıt gövdesini vermediği için `.ico` imzası
  denetlenemez; `image/*` içerik türü şarttır.
- **Yaygın değer zayıfa düşer.** Bir güçlü değer çalışma alanında ikiden fazla kayıtta
  görülüyorsa (joker sertifika, paylaşılan barındırma, çerçevenin hazır favicon'u) o değer o
  çift için zayıf sayılır. Bu durumda değer sinyal listesinde notla görünür.

Bu eşik bilinçli olarak tutucudur: kaçırılan bir öneri, kullanıcının `assets merge` ile elle
yapabileceği bir birleştirmedir. Yanlış bir öneri ise yanlış bir kanıt bağlantısına yol açabilir.

## Kararlar

| Karar | Etki |
|---|---|
| **accept** | `assets merge` ile aynı yol: takma ad kaydı ve karar **aynı veritabanı işleminde** yazılır. Biri yazılamazsa ikisi de yazılmaz. Kapsam durumları ayrı kalır; geri almak: `orbis assets unmerge <takma ad>`. Kabul edilmiş bir çift, ayrılsa da yeniden önerilmez. |
| **reject** | Kalıcı: işaretler yeniden gözlense de aynı çift bir daha önerilmez (`--state rejected` ile görünür). |

Kararlar kim/ne zaman/not ile `correlation_suggestions` tablosunda (şema 9) ve denetim
günlüğünde (`correlation.suggestion.accepted|rejected`) saklanır. Zaten birleştirilmiş çiftler
önerilmez. Açık öneriler her listelemede gözlemlerden yeniden hesaplanır. Eşiği artık geçmeyen
açık öneri kaldırılır; bu bir karar kaybı değildir.

## Sınırlar

- **Öneri hiçbir taramanın girdisi değildir.** Kapsam kararları, taramalar, workflow'lar,
  sonraki tarama önerileri ve raporlar öneri tablosunu okumaz. Bunu bir kaynak taraması testi ve
  davranış testi doğrular. Kapsam dışı bir kayıt öneride yer alsa da, kabul edilse de taranamaz.
- **Ağ yok.** Öneri hesabı, kabul ve ret yalnızca saklanan gözlemleri kullanır. Ağsız ad
  alanında hiçbir bağlantı denemesi olmadığı test edilir
  (`tests/integration/test_lab_correlation.py`).
- **Eski taramalar Seviye 3 işareti taşımaz.** `-hash`/`-tls-grab` olmadan alınmış ham çıktıda
  bu alanlar yoktur; `httpx_jsonl@2` ile replay etmek işaret üretmez. Öneriler yalnızca **yeniden
  taranmış** kayıtlar içindir.
- **Favicon için `--favicon` gerekir.** Her URL'nin aynı kökenindeki `/favicon.ico` ayrı bir
  hedef olarak eklenir; kendi kapsam kararından ve ADR-013 doğrulamasından geçer. httpx'in
  `-favicon` bayrağı kullanılmaz: o bayrak sayfadaki `<link rel=icon href>`'i izler ve mutlak
  bağlantıyı kendi ana bilgisayarından ister. Yani hedefin HTML'i orbis'in hangi hosta
  bağlanacağını seçerdi.
- Çiftler aynı türdendir (IP↔IP, ad↔ad); `assets merge` ile aynı kural.
