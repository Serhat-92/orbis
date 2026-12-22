# İngilizce arayüz
- İngilizce arayüzde Türkçe kalan metinler çevrildi (1.0 lab demosunda görüldü): komut
  önizlemesinde `Parametre` başlığı, `sn` birimi (`900 s`) ve `Scans` etiketi (`Scan`);
  `findings list` ve `workspace info`'da `Konum`, `Mod`; `workflow list`'te `DURUM` ve `sn`.
- Öneri gerekçeleri (`rules/suggestions.yaml`) ve kural bulgularının başlık/açıklamaları
  (`rules/findings.yaml`) CLI ve TUI'de arayüz dilinde gösterilir. `--json` çıktısı ve raporlar
  değişmedi (kayıttaki metin olduğu gibi).
- Envanter özeti tekil/çoğul: `+1 host`, `+2 services`.
- `orbis.i18n.pgettext`: aynı Türkçe metnin bağlama göre farklı çevirisi (tekil "Scan", sayı
  satırı "Scans"); `scripts/i18n.py` `msgctxt`'i ve kural dosyalarındaki metinleri çıkarır.
  Türkçe arayüz değişmedi.
