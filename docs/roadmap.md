# Yol haritası ve ilerleme

Kaynak: proje tanıtım dokümanı v2.0, bölüm 16 ve Ek F.

## Ek F backlog durumu

| # | Görev | Durum |
|---|---|---|
| 1 | Depo iskeleti (pyproject, uv.lock, Ruff, Mypy, pytest, CI) | ✔ |
| 2 | ADR-001 … ADR-006 + lisans ADR'si | ✔ |
| 3 | Güncel araç sürümleriyle çıktı formatı doğrulaması | ◐ Nmap 7.99 ve Gobuster 3.8.2 gerçek çıktıyla; FFUF/WhatWeb/httpx belgeye göre |
| 4 | Normalizasyon + Hypothesis | ✔ |
| 5 | Scope kural modeli ve değerlendirici + özellik testleri | ✔ (DNS farkındalığının temel hali dahil) |
| 6 | CommandSpec, Adapter, Parser protokolleri | ✔ |
| 7 | Execution Engine + sahte araç testleri | ✔ |
| 8 | Hedef doğrulama, argüman enjeksiyonu testleri (T1, T2) | ✔ |
| 9 | Workspace dizin yapısı ve yol güvenliği (T4) | ✔ |
| 10 | SQLite katmanı (WAL, tek yazıcı, Alembic `0001`, göç öncesi yedek) | ✔ |
| 11 | Nmap adaptörü + profiller | ✔ |
| 12 | `nmap_xml@1` + iki sürüm fixture/golden | ✔ |
| 13 | Command Preview & Explain + KB formatı | ✔ |
| 14 | CLI: init, scope, scan services, history, assets | ✔ |
| 15 | audit.jsonl + terminal çıktısı temizleme (T9) | ✔ |

## Faz 3 (v0.3.0) durumu

| Kapsam | Durum |
|---|---|
| Coverage kayıtları (Nmap, FFUF, WhatWeb) | ✔ `faz-3/coverage` — Nmap `scaninfo` tabanlı, host bazında; sonuç yürütme durumuna bağlı |
| Scan Diff Engine (bölüm 9) ve `orbis diff` | ✔ `faz-3/coverage` |
| Hostname ve HostnameResolution; DNSx adaptörü | ✔ `faz-3/dns` |
| Korelasyon Seviye 1 ve 2; birleştirme/ayırma; çelişki işaretleme | ✔ Seviye 1–2 `faz-3/dns`; birleştirme/ayırma ve çelişki işaretleme `faz-3/correlation` |
| Finding modeli, parmak izi ve durum yaşam döngüsü | ✔ `faz-3/findings` — kural dosyasıyla türetme; Seviye 3 benzer bulgu önerileri ☐ |
| DNS çözümleme farkında kapsam kontrolü (10.4) ve aday akışı (10.5) | ✔ `faz-3/dns` |
| `first_seen` / `last_seen` ve tarama geçmişi görünümleri | ◐ alanlar var; görünümler ☐ |
| Rapora "Değişiklikler" bölümü (Ek E §4) | ☐ |

### Faz 3 bitti tanımı

- [x] Aynı lab hedefinin farklı zamanlardaki sonuçları karşılaştırılabiliyor (`orbis diff`).
- [x] Dar kapsamlı ikinci tarama, kapsamadığı servisleri `UNVERIFIED` gösteriyor; hiçbir koşulda
  `REMOVED` göstermiyor (`tests/unit/test_diff_flow.py`, `tests/property/test_diff_props.py`,
  lab: `test_narrow_rescan_is_unverified_with_real_nmap`).
- [x] İki araçtan gelen aynı servis tek kayıt, iki kaynak olarak görünüyor
  (`tests/unit/test_curation.py::test_nmap_and_whatweb_same_service_one_record_two_sources`).
- [x] Kapsam dışı IP'ye çözümlenen bir alan adı ağ taramasında reddediliyor; Execution Engine'e hiç ulaşılmıyor
  (`tests/security/test_candidates.py`, lab: `tests/integration/test_lab_dns.py`).
- [x] Normalizasyon fonksiyonlarının Hypothesis testleri geçiyor (Faz 1'den).

## Faz 2 (v0.2.0) durumu

| Kapsam | Durum |
|---|---|
| FFUF (JSON), WhatWeb (JSON), HTTPX (JSONL) adaptör + parser | ✔ (gerçek lab çıktılarıyla fixture; ffuf v2.3.0, WhatWeb 0.6.4, httpx 1.13.0) |
| Gobuster + metin parser (`text-fallback`) | ✔ (gerçek 3.8.2 lab çıktısı) |
| Plugin registry (entry point) + manifest doğrulama | ✔ |
| `orbis doctor` (varlık, sürüm, yanlış program, wordlist, yetki) | ✔ |
| Öneri motoru (workflow v1) | ✔ |
| Endpoint ve Technology tabloları | ✔ (göç `0002`) |
| Markdown rapor (kanıt bağlantılı) | ✔ |
| Beginner/Advanced, `--raw-args`, `--dry-run`, `--json` | ✔ |
| Log ve rapor maskeleme (T6) | ✔ |
| `orbis import nmap` | ✔ |
| Laboratuvar (docker-compose) + entegrasyon testleri | ✔ (beş gerçek araç; yalnızca lab portları) |

### Faz 2 bitti tanımı

- [x] Nmap → öneri → FFUF + WhatWeb akışı tek workspace'te; sonuçlar aynı varlık ağacında
  (`tests/unit/test_phase2_flow.py`).
- [x] Her parser için gerçek lab çıktılı fixture (normal, boş, kısmi) ve golden testleri.
- [x] `doctor` eksik aracı ve desteklenmeyen sürümü doğru raporluyor.
- [x] Markdown rapordaki her keşif ham dosya yoluna ve komuta referans veriyor.
- [x] Rapor ve loglarda `Authorization` başlığı maskeleniyor (test).
- [x] Entegrasyon testleri CI'da laboratuvara karşı çalışıyor (`integration` job'u).

### Bilinçli sınırlamalar

- Yönlendirme takibi tüm web araçlarında kapalı ve ham argümanla açılamıyor; hedef URL'nin kapsam
  kontrolüyle açılması Faz 3'teki DNS/aday akışıyla birlikte gelecek.
- Hostname tabanlı URL'ler, IP'si bilinmiyorsa bir servise bağlanamayabilir ("servise bağlanamayan
  endpoint'ler" olarak raporlanır); DNS çözümleme modeli Faz 3'te.

## Faz 1 bitti tanımında açık kalanlar

- [x] Alembic ilk göç ve göç öncesi yedek.
- [x] `sudo` ile tek seferlik yükseltme akışı (`--sudo`; `sudo -n`, önbellekteki kimlik, `--yes` yasak).
- [x] Test kapsamı CI'da ölçülüyor: genel ≥ %75, çekirdek ≥ %85, parser ≥ %90 (`scripts/coverage_gate.py`).
- [ ] Gerçek lab fixture'ları (lab ortamı Faz 2'de; şu an 7.94/7.95 elle hazırlanmış, 7.993 gerçek).
- [ ] Gerçek `sudo` ile iptal testi (CI'da sahte sudo ile test ediliyor; bkz. aşağıdaki not).
- [ ] PyPI v0.1.0 yayını ve nihai proje adı (kullanıcı kararı).

### Not: sudo ve iptal

Platform yükseltilmiş sürece doğrudan sinyal gönderemeyebilir. İptalde SIGTERM `sudo`
sürecine gider; sudo bunu yükseltilmiş komuta iletir. SIGKILL ise iletilemez: araç
SIGTERM'i yok sayarsa root süreç yetim kalabilir. Bu nedenle `--sudo` yalnızca açık
etkileşimli onayla çalışır ve kalıcı çözüm olarak `setcap cap_net_raw,cap_net_admin+eip $(which nmap)`
önerilir.
