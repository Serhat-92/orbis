# Yol haritası ve ilerleme

Kaynak: proje tanıtım dokümanı v2.0, bölüm 16 ve Ek F.

## Ek F backlog durumu

| # | Görev | Durum |
|---|---|---|
| 1 | Depo iskeleti (pyproject, uv.lock, Ruff, Mypy, pytest, CI) | ✔ |
| 2 | ADR-001 … ADR-006 + lisans ADR'si | ✔ |
| 3 | Güncel araç sürümleriyle çıktı formatı doğrulaması | ◐ Nmap 7.99 doğrulandı; diğerleri Faz 2 |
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
