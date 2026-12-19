# 09 — Güven seviyeleri ve T5

English: [09-trust](../en/plugin-guide/09-trust.md)

| Seviye | Kaynak |
|---|---|
| `core` | orbis'le gelen adaptörler |
| `verified` | Bakımcıların incelediği dağıtım **ve sürüm** (`plugins/data/verified.yaml`) |
| `community` | Kurulu ve kullanıcının onayladığı diğer paketler |
| `local` | `orbis plugin dev <dizin>` ile geliştirici modu |

Seviye manifestteki beyandan değil **kaynaktan** belirlenir; `trust:` alanı yok sayılır.
Onaylanmamış bir plugin'in kodu hiç içe aktarılmaz.

## T5: community plugin tam yetkili koddur

Onaylanan bir plugin orbis süreciyle **aynı yetkide** çalışır: dosyalarınızı okuyabilir, ağa
çıkabilir, workspace veritabanına yazabilir. Sözleşme testleri (SDK003, SDK005 …) dürüst bir
plugin'in hatalarını yakalar; **kötü niyetli bir plugin'i durdurmaz**. `verified` bir inceleme
işaretidir, yalıtım değildir. Yalıtım ve imzalama Faz 6'da araştırıldı:
[araştırma raporu](../research/plugin-isolation.md).

Kullanıcı olarak: yalnızca kaynağını incelediğiniz veya güvendiğiniz plugin'leri onaylayın;
`orbis plugin list` her plugin'in seviyesini ve dağıtımını gösterir, `orbis plugin revoke`
onayı geri alır. Plugin yazarı olarak: bağımlılıklarınızı az tutun, sabitleyin ve
`pip-audit` ile denetleyin.

## Kullanıcıya gösterilecek uyarı

README'de ve bu rehberde (`orbis plugin install` ekranı aynı uyarıyı kısaca verir):

> **Plugin'ler kod çalıştırır.** Bir orbis plugin'ini onayladığınızda (`orbis plugin
> install`), o paketin kodu orbis ile aynı yetkide çalışır: dosyalarınızı okuyabilir, ağa
> erişebilir, workspace'inizdeki müşteri verisini görebilir ve tarama sonuçlarını
> değiştirebilir. `verified` işareti, bakımcıların o sürümü incelediğini gösterir; bir
> güvenlik sınırı değildir. Yalnızca kaynağını incelediğiniz ya da yayımlayanına
> güvendiğiniz plugin'leri onaylayın; sürüm değiştiğinde onay yeniden istenir. Hassas
> müşteri verisi içeren workspace'lerde community plugin kullanmayın.

Yalıtım seçenekleri ve önerilen yol: [araştırma raporu](../research/plugin-isolation.md)
(ADR-012 ve ADR-013 kabul edildi ve Faz 7 dal 2'de uygulandı; ADR-010 ve ADR-011 Önerildi,
v1.1'e ertelendi).
