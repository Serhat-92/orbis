# 08 — Yayın

English: [08-publishing](../en/plugin-guide/08-publishing.md)

- **Paket adı**: `orbis-<araç>`; entry point grubu `orbis.plugins`, ad manifest `id`'si.
- **Bağımlılık**: `orbis-recon` (alt sınır koymayın). Uyumluluğu platform sürümü değil
  manifestteki `plugin_api` belirler: desteklenmeyen sürüm açık bir hatayla (`E2005`)
  reddedilir, platform çökmez. Bir `plugin_api` kaldırılmadan önce en az bir küçük platform
  sürümü boyunca uyarı verilir.
- **Sürümleme**: SemVer. Kullanıcı onayı paket sürümüne bağlıdır; her yeni sürüm yeniden
  onay ister (`orbis plugin install`). Bu bilerek böyledir (T12).
- **Yayın**: PyPI'ye güvenilir yayıncı (trusted publishing) ile, uzun ömürlü API anahtarı
  olmadan. Şablondaki CI iş akışı sözleşme testlerini ve `pip-audit`'i çalıştırır.
- **Değişiklik günlüğü**: parser sürümü (`@2`) veya risk/test türü değişikliklerini açıkça
  yazın; kullanıcı onayı bunlara dayanır.

Kullanıcının kurulumu:

```bash
pip install orbis-acmescan
orbis plugin install orbis-acmescan    # uyarıyı okur, onaylar
```

orbis paketi kendisi indirmez; kurulu olmayan paket için `E2008` verir.
