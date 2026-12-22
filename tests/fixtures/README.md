# Fixture'lar (spec 17.2)

## Gerçek araç çıktıları — `tests/fixtures/<araç>/<sürüm>/`

Lab ortamında (`lab/docker-compose.yml`, yalnızca 127.0.0.1) platformun kendisiyle çalıştırılıp
`scripts/capture_fixtures.py` ile yakalanmıştır. Her fixture'ın yanındaki `<ad>.meta.yaml`
araç sürümünü, tam komut satırını, varyantı ve yakalama zamanını içerir.

| Araç | Sürüm | normal | boş | kısmi/bozuk |
|---|---|---|---|---|
| Nmap | 7.993 | `lab_services.xml`, `lab_deep.xml` (deep profili: NSE betik çıktısı) | `no_open_ports.xml` (lab web konteynerinde kapalı 1-10) | `lab_services_truncated.xml` |
| FFUF | 2.1 (modül v2.3.0) | `basic.json` | `empty.json` (bulunmayan kelimeler) | `truncated.json` |
| WhatWeb | 0.6.4 | `basic.json` | `empty.json` (HTTP olmayan lab portu) | `truncated.json` |
| httpx (ProjectDiscovery) | 1.13.0 | `basic.jsonl` | `empty.jsonl` (`-mc 599`) | `truncated.jsonl` |
| Gobuster | 3.8.2 | `basic.txt` | `empty.txt` | `truncated.txt` |

- "Kısmi" varyant, normal çıktının ilk %60'ıdır (yarıda kalan çalıştırma); diğerleri doğrudan gerçektir.
- Temizleme: `127.0.0.1` → `192.0.2.10`, lab konteyner IP'si → `192.0.2.20`, `localhost` →
  `lab.example.com`, mutlak yollar → `WORKSPACE` / `REPO` / `HOME`.
- Golden dosyalar: `python -m tests.golden.update_golden` (farklar kod incelemesinde gözle kontrol edilir).
- Yeniden yakalama:

  ```bash
  lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
  ORBIS_LAB_URL=http://127.0.0.1:18080/ python scripts/capture_fixtures.py
  ```

## Sentetik fixture'lar — `tests/fixtures/synthetic/`

Elle hazırlanmıştır; gerçek çıktıyla kolayca üretilemeyen durumlar için tutulur ve golden
testlerine dahil değildir. Bkz. `synthetic/nmap/README.md`.

| Dosya | Amaç |
|---|---|
| `synthetic/nmap/7.94`, `7.95` | Eski sürüm biçimi (`hosthint` yok), script çıktısı, OS tahmini, iki host |
| `synthetic/ffuf/2.1/basic.json` | `javascript:` URL'si (geçersiz kayıt atlanmalı), sorgu parametresi |
| `synthetic/whatweb/0.5/*` | Eski sürüm, birden çok eklenti, kesilmiş JSON dizisi kurtarma |
| `synthetic/httpx/1.6/basic.jsonl` | `failed: true`, eski alan adları (`status-code`), bozuk satır |
| `synthetic/gobuster/3.6/basic.txt` | 3.6 biçimi (baştaki `/`, mutlak yönlendirme), tanınmayan satır |
