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
- **Zorunlu bayraklar** (her profilde, ham argümanla bile; profilde/ham argümanda görünmeleri
  `-duc=false` gibi geri alma dahil reddedilir): `-duc` (motor ve şablon güncelleme denetimi),
  `-ni` (interactsh/OAST), `-ept dns,whois` (dış çözücülere ve whois sunucularına sorgu gönderen
  şablon türleri). Ayrıca şablon indirme kaynakları ortam değişkenleriyle kapatılır
  (`DISABLE_NUCLEI_TEMPLATES_{PUBLIC,GITHUB,GITLAB,AWS,AZURE}_DOWNLOAD=true`). Önizlemede her
  birinin açıklaması görünür.
- **IP sabitleme**: ad içeren URL'ler kapsamda doğrulanan IP'ye çevrilir (`-H Host: …`, `-sni`);
  nuclei hedef için DNS sorgusu yapmaz (varsayılan çözücüleri 1.1.1.1/8.8.8.8 gibi dış
  sunuculardır). `-H` ve `-sni` kullanıcıya kapalıdır.
- **Bilinen, kapatılamayan deneme**: nuclei'nin bağımlılığı projectdiscovery/cdncheck (v1.4.0)
  süreç başlarken `[2001:4860:4860::8888]:53`'e bir UDP `connect` yapar (IPv6 yoklaması). UDP
  `connect` tek başına paket göndermez; ağsız testte bu tek deneme dışında hiçbir dış deneme
  olmadığı ve o sokete veri gönderilmediği doğrulanır (`tests/integration/test_offline_guard.py`).
- **Diğer dış servisler kapalı**: Şablon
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
