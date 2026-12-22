# CHANGELOG parçaları
- PR'lar artık `CHANGELOG.md`'yi değiştirmez; her PR `changelog.d/<PR-no ya da kısa-ad>.<tür>.md`
  parçası ekler (türler: `breaking` → KIRICI, `security`, `added`, `changed`, `fixed`, `docs`).
  Yalnızca sürüm PR'ı (`release/*`) `scripts/changelog.py build` ile parçaları birleştirip siler.
  Neden: her birleştirmeden sonra açık PR'lar `CHANGELOG.md`'de çakışıyordu.
- CHANGELOG bekçisi (`scripts/check_breaking.py`) artık **zorunlu `test` işinde** çalışır; ayrı
  `breaking-guard` işi kaldırıldı (zorunlu kontrol değildi, yani kırıcı değişiklik bekçisi
  birleştirmeyi durdurmuyordu). Kurallar: `CHANGELOG.md`'ye dokunan PR durur; parçasız PR durur
  (Dependabot hariç); anlık görüntü değişip bu PR'da **KIRICI** içeren parça yoksa durur;
  geçersiz parça (ad, tür, `breaking`'de KIRICI) durur; sürüm PR'ı parça bırakamaz.
- `scripts/release_check.py`: `changelog.d/`'de birleştirilmemiş parça kalırsa yayın durur.
