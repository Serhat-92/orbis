# rapor: varsayılan ad `report-<zaman>` (B-10)
- **Davranış değişikliği:** `orbis report generate` `--name` verilmeden çalışınca rapor artık
  `reports/report-<UTC zaman>.<biçim>` olarak yazılır (önceden `rapor-<zaman>`); arayüz
  dilinden bağımsız. Önceki adlara bakan betikler güncellenmeli. Eski raporların adı
  değişmez. `--name` yardımı, `docs/reports.md` ve CLI başvurusu (tr+en) güncellendi.
