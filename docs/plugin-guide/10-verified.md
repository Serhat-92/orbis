# 10 — `verified` kabul kriterleri ve başvuru

`verified`, bakımcıların bir plugin'in **belirli bir sürümünü** incelediğini gösterir. Bir
inceleme işaretidir; yalıtım sağlamaz ([09](09-guven.md)).

## Kriterler (spec 18.4)

Otomatik (`orbis plugin test . --verified` yeşil olmalı):

- [ ] Geçerli manifest, desteklenen `plugin_api` (SDK002)
- [ ] Beyan edilmiş risk düzeyi ve test türü (manifest şeması zorunlu kılar)
- [ ] En az **iki araç sürümü** için fixture + golden (SDK013, SDK014)
- [ ] Argv'deki tüm parametreler için KB girdisi (SDK011)
- [ ] Shell yok (SDK006), saf `build()` (SDK005), hedefler `--` sonrasında (SDK007, SDK009)
- [ ] `forbidden_raw_flags` beyan edilmiş (SDK008), coverage beyanı (SDK010)
- [ ] Yalnızca `orbis.sdk` içe aktarımı (SDK003)

İnceleme (bakımcı):

- [ ] Risk ve test türü aracın gerçek davranışıyla tutarlı; yüksek riskli işlemler ayrı profilde
- [ ] `forbidden_raw_flags` aracın dosya/komut/yapılandırma bayraklarının tamamını kapsıyor
- [ ] Fixture'lar gerçek araç çıktısı (lab), temizlenmiş; `meta.yaml` kaynağı açık
- [ ] Plugin kodu ağ, süreç veya dosya erişimi yapmıyor (yalnızca platform aracı çalıştırır)
- [ ] Bağımlılıklar az ve sabitlenmiş; `pip-audit` temiz; lisans uyumlu
- [ ] Yayın güvenilir yayıncı ile; depo ve PyPI sahipliği tutarlı

## Başvuru akışı

1. Plugin deposunda CI yeşil (`orbis plugin test . --verified`, `pytest`, `pip-audit`).
2. orbis deposunda **"Plugin verified başvurusu"** başlıklı bir issue açın: dağıtım adı,
   sürüm, depo bağlantısı, yukarıdaki kontrol listesi.
3. Bakımcı incelemesi; bulgular issue'da kapatılır.
4. Kabul edilirse bir PR `src/orbis/plugins/data/verified.yaml`'a dağıtımı, **incelenen
   sürümleri** ve tarihi ekler; bir sonraki orbis sürümüyle yayımlanır.
5. Yeni plugin sürümleri yeniden inceleme gerektirir; incelenmemiş sürüm `community`
   seviyesinde kalır.
