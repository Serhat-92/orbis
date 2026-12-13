# orbis-nuclei

[orbis](https://github.com/Serhat-92/orbis) için [Nuclei](https://github.com/projectdiscovery/nuclei)
adaptörü. Topluluk plugin'i: çekirdekten ayrı paket, yalnızca `orbis.sdk`.

```bash
pip install ./plugins/orbis-nuclei        # orbis deposundan
orbis plugin install orbis-nuclei         # uyarıyı okuyun, onaylayın
orbis scan run nuclei http://127.0.0.1:18080/
```

## Güvenlik davranışı

- **Risk şablon etiketlerinden**: `intrusive`, `dos`, `fuzz`, `bruteforce`, `brute-force`
  etiketlerinin tamamı dışlanmadıkça ya da biri açıkça seçildiğinde (`-tags`, `-itags`) tarama
  **MÜDAHALECİ** olur: test türü `intrusive` (kapsamda ayrıca izin gerekir) ve güçlü onay
  (toplu `--yes` yetmez). Dosyadan okunan etiket listesi temkinli olarak müdahaleci sayılır.
  `-dast`/`-fuzz` her zaman müdahalecidir.
- **Profiller**: `standard` (yalnızca `info`, müdahaleci etiketler dışlı), `deep` (tüm dereceler,
  müdahaleci etiketler dışlı), `intrusive` (hepsi; MÜDAHALECİ).
- **Dış servisler kapalı**: güncelleme denetimi (`-duc`), interactsh/OAST (`-ni`). Şablon
  indirme/güncelleme, ağdan şablon/iş akışı (`-turl`, `-wurl`, `-ai`), PDCP bulut, uncover,
  DAST sunucusu, proxy, yönlendirme takibi, tüm IP'leri tarama, port taraması, yerel kod ve dosya
  erişimi (`-code`, `-file`, `-lfa`, `-headless`) ve dosya yazan dışa aktarımlar yasaktır.
- **Şablonlar**: kullanıcının kendi `nuclei-templates` dizini veya `-t <yerel yol>` (Advanced).
  orbis şablon indirmez; şablonlarınızı siz kurar ve güncellersiniz.
- **Bulgular**: her eşleşme bir bulgu; önem derecesi şablonun kendisinden (platform uydurmaz),
  sinyal `direct` (güven `firm`). `tech` etiketli şablonların eşleştirici adı teknoloji olur.

## Testler

Fixture'lar lab'dan gerçek nuclei 3.11.1 çıktısıdır (`lab-templates/` + `lab/docker-compose.yml`).
`verified` için ikinci bir nuclei sürümünden fixture gerekir (henüz yok).

```bash
orbis plugin test plugins/orbis-nuclei
ORBIS_LAB_URL=http://127.0.0.1:18080/ pytest -m integration tests/integration/test_lab_plugins.py
```
