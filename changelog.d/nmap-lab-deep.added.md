# nmap: deep profili lab kaydı
- `tests/fixtures/nmap/7.993/lab_deep.xml`: deep profilinin (`--script "default and not
  (external or broadcast)"`) lab'daki gerçek nmap 7.993 çıktısı ve golden'ı; `scripts/
  capture_fixtures.py` bunu da yakalar. İlk gerçek NSE betik çıktısı fixture'ı (önceki betik
  fixture'ları sentetikti). Yönlendirme deneyi: NSE betikleri 127.0.0.1'den 127.0.0.2'ye
  yönlendirmeyi izlemedi (127.0.0.2'ye 0 bağlantı).
