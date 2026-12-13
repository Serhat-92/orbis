# orbis-subfinder

[orbis](https://github.com/Serhat-92/orbis) için [Subfinder](https://github.com/projectdiscovery/subfinder)
adaptörü. Topluluk plugin'i: çekirdekten ayrı paket, yalnızca `orbis.sdk`.

```bash
pip install ./plugins/orbis-subfinder
orbis plugin install orbis-subfinder
orbis scope add example.com --tests passive
orbis scan run subfinder example.com
```

## Davranış

- **PASİF**: hedefe paket gönderilmez (`contacts_target: false`, test türü `passive`).
  Subfinder üçüncü taraf pasif kaynaklara (sertifika şeffaflığı, DNS veri kümeleri …) sorar;
  bu sorgular internete çıkar ama hedef sisteme değil.
- **Bulunan adlar kapsam adayıdır** (spec 10.5): envantere ad olarak girer, kapsam kurallarınca
  tanımlı değilse öneri motorunun ve taramaların girdisi olmaz. Kapsamı genişletmek
  kullanıcının kararıdır (`orbis scope add …`).
- **Zorunlu bayrak**: `-duc` (güncelleme denetimi kapalı) her profilde eklenir; profilde veya
  ham argümanda görünmesi (`-duc=false`, `-up` dahil) reddedilir. Önizlemede `-d` açıklaması
  pasif kaynakların internete sorulduğunu söyler.
- Girdi alanının altında olmayan adlar atlanır (uyarı + `PARTIAL`).
- **Yasak**: çözümleme yapan seçenekler (`-active`, `-nW`, `-ip`, `-oI`), girdi/çıktı ve
  sağlayıcı (API anahtarı) dosyaları, yapılandırma, proxy, güncelleme. API anahtarlarınızı
  subfinder'ın kendi yapılandırmasında tutun; orbis onları okumaz.

## Testler

Fixture'lar **sentetiktir**: gerçek çıktı internetteki pasif kaynaklara sorgu gerektirir ve bu
depoda yapılmaz. `verified` için gerçek (temizlenmiş) çıktı ve iki araç sürümü gerekir.

```bash
orbis plugin test plugins/orbis-subfinder
```
