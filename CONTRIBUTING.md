# Katkı Rehberi

1. Bir issue açın veya mevcut bir issue'yu üstlenin.
2. Dal açın, değişikliği küçük ve odaklı tutun.
3. `ruff check . && ruff format --check . && mypy && pytest` yeşil olmalı.
4. Yeni parser → fixture + golden dosya zorunlu (`tests/fixtures`, `tests/golden`).
5. Fixture'larda gerçek IP/alan adı yerine belgeleme aralıkları kullanın
   (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com`).
6. Yeni dış süreç çağrısı yalnızca `aracim.execution` üzerinden yapılır (ADR-003).
7. Mimari kararlar `docs/adr/` altında ADR olarak kaydedilir.
