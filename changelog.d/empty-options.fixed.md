# CLI: boş seçenek değeri reddedilir (B-05)
- `--ports ""` yok sayılıyor ve profilin portları (ör. `--top-ports 1000`) taranıyordu. Artık
  E1001 ile reddedilir (`--ports cannot be empty.`); yalnızca boşluk da aynı.
- Aynı kalıp (boş değer = verilmemiş) şu seçeneklerde de vardı, hepsi reddedilir:
  - `scan … --raw-args ""` (E1000) ve `--timeout 0` (E1000; önceden profilin süresi kullanılıyordu);
  - `scope add` / `scope candidates accept --tests ""` (veya `","`): önceden **tüm test türlerini,
    müdahaleci dahil,** veriyordu; artık kullanım hatası (çıkış 2), kural eklenmez;
  - `report generate --name ""` (E1008; önceden varsayılan ad), `replay run --parser ""`
    (E5002; önceden taramanın parser'ı) ve `assets suggestions accept --canonical ""` (E1014;
    önceden öneride A).
- Değişmeyenler: TUI formlarında boş alan "varsayılan" anlamını korur; `--note ""` not
  yazmamakla aynıdır.
