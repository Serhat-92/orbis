# Raporlar

`orbis report generate` workspace'i paylaşılabilir bir belgeye dönüştürür. Üç biçim aynı veri
modelinden (`orbis/reporting/model.py`, `ReportModel`) üretilir; içerik ve bölümler aynıdır.

```bash
orbis report generate                       # Markdown (varsayılan)
orbis report generate -f html               # tek dosya HTML
orbis report generate -f json               # şemalı JSON
orbis report generate -f html -o ~/rapor.html   # ek kopya (var olan dosya ezilmez, E1017)
orbis report generate --diff 0001 0004      # Değişiklikler bölümünde bu taramalar
```

Rapor her zaman `<workspace>/reports/<ad>.<biçim>` olarak yazılır (izin 600); `--name`
verilmezse ad `report-<UTC zaman>` olur (ör. `report-20261226T090507Z.html`; 1.0.0rc6'dan önce
`rapor-…`). SHA-256 özeti
`reports` tablosuna ve audit log'a kaydedilir. `--diff` verilmezse son iki çalışma (aynı araç ve
hedef) karşılaştırılır. `--since` henüz yok (Faz 5 planında ertelenenler arasında).

## Bölümler (Ek E)

Özet, varlıklar (servisler, endpoint'ler, çelişkiler, son çalışmada `REMOVED`/`UNVERIFIED`
işaretleri), bulgular (durum notları ve kanıtlarla), değişiklikler (kapsam farkında diff),
keşifler ve kanıtlar, çalıştırılan komutlar. HTML ve JSON ayrıca kanıt dosyalarını yol, boyut ve
SHA-256 ile listeler.

## Güvenlik

- **Maskeleme (T6) tek noktada:** modele giren her metin temizlenir (kontrol karakterleri, T9) ve
  maskelenir (`Authorization`, `Cookie`, `token=` …). Hiçbir biçim maskelemeyi atlayamaz. Ev
  dizini `~`, workspace yolu `<workspace>` olarak kısaltılır.
- **HTML (T8):** Jinja2 `autoescape=True`; hedef kaynaklı metin (sayfa başlığı, banner, URL) asla
  etiket, öznitelik veya bağlantı olmaz. JavaScript yok. CSP meta etiketi:
  `default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'` — sayfa
  hiçbir harici kaynak (betik, stil, resim, yazı tipi) yükleyemez. Tek bağlantı türü, workspace
  içindeki kanıt dosyalarına göreli yoldur (`../scans/0004/raw.json`); bu yüzden bağlantılar
  rapor `reports/` dizinindeyken çalışır, `--output` kopyasında çalışmaz.
- Renk tek başına bilgi taşımaz: önem derecesi (`◆ high`, `▲ medium`, `ℹ info`), diff statüsü
  (`+ NEW`, `− REMOVED`, `? UNVERIFIED`) ve uyarılar (`⚠`) sembol ve metinle de yazılır.
  Yazdırma stil sayfası vardır (siyah-beyaz, bağlantı hedefi parantez içinde).

## JSON şeması

JSON çıktısı `ReportModel`'in kendisidir; `schema_version` alanı taşır (şu an `1.0`). JSON Schema
(draft 2020-12): [schemas/report-v1.json](schemas/report-v1.json). Şema modelden üretilir ve
testte karşılaştırılır (`ORBIS_UPDATE_GOLDEN=1 pytest tests/unit/test_report_formats.py` ile
yeniden üretilir). Uyumsuz bir model değişikliği `schema_version`'ı artırmalıdır.

Örnekler (gerçek lab workspace'i): [examples/](examples/).
