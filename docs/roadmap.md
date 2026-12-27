# Yol haritası ve ilerleme

Kaynak: proje tanıtım dokümanı v2.0, bölüm 16 ve Ek F.

## Ek F backlog durumu

| # | Görev | Durum |
|---|---|---|
| 1 | Depo iskeleti (pyproject, uv.lock, Ruff, Mypy, pytest, CI) | ✔ |
| 2 | ADR-001 … ADR-006 + lisans ADR'si | ✔ |
| 3 | Güncel araç sürümleriyle çıktı formatı doğrulaması | ◐ her çekirdek araç **tek sürümün** gerçek lab çıktısıyla (Nmap 7.993, FFUF 2.1 / modül v2.3.0, WhatWeb 0.6.4, httpx 1.13.0, Gobuster 3.8.2, DNSx 1.3.1; [tests/fixtures/README.md](../tests/fixtures/README.md)); ikinci sürüm yalnızca Nmap için, o da sentetik (7.94, 7.95) |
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

## Faz 7 (v1.0.0) durumu

Plan: [plans/faz-7.md](plans/faz-7.md). Kararlar (2026-12-16): yerel AI ve plugin host
(ADR-010/011) v1.1+; ADR-012 ve ADR-013 kabul edildi (dal 2); `--json` taahhüdü 7 komut (dal 5'te
`assets suggestions` eklendi: 8); KB "desteklenen parametreler"; PyPI yayını bakımcıda (dal 7).

| Dal | Durum |
|---|---|
| 1 `faz-7/stability-contract` — uyumluluk taahhüdü ve testleri | ✔ [#53](https://github.com/Serhat-92/orbis/pull/53) |
| 2 `faz-7/plugin-hardening` — ADR-013, ADR-012 (kabul edildi), SDK015 | ✔ [#56](https://github.com/Serhat-92/orbis/pull/56) |
| 3 `faz-7/replay` — en küçük işe yarar Replay | ✔ [#57](https://github.com/Serhat-92/orbis/pull/57) |
| 4 `faz-7/kb-complete` — tam KB ve çeviri ([knowledge-base.md](knowledge-base.md)) | ✔ şema ve nmap [#68](https://github.com/Serhat-92/orbis/pull/68); httpx [#71](https://github.com/Serhat-92/orbis/pull/71), dnsx [#72](https://github.com/Serhat-92/orbis/pull/72), ffuf [#73](https://github.com/Serhat-92/orbis/pull/73), gobuster [#74](https://github.com/Serhat-92/orbis/pull/74), whatweb [#75](https://github.com/Serhat-92/orbis/pull/75); güvenlik [#67](https://github.com/Serhat-92/orbis/pull/67), [#70](https://github.com/Serhat-92/orbis/pull/70) |
| 5 `faz-7/correlation-l3` — Seviye 3 önerileri ([correlation-l3.md](correlation-l3.md)) | ✔ [#65](https://github.com/Serhat-92/orbis/pull/65) |
| 6 `faz-7/performance` — büyük workspace'ler ([performance.md](performance.md)) | ✔ [#66](https://github.com/Serhat-92/orbis/pull/66) |
| 7 `faz-7/release-process` — PyPI trusted publishing ve attestation (yayın: bakımcı) | ✔ [#92](https://github.com/Serhat-92/orbis/pull/92); `1.0.0rc1` [TestPyPI](https://test.pypi.org/project/orbis-recon/1.0.0rc1/)'de, attestation doğrulandı ([çalışma](https://github.com/Serhat-92/orbis/actions/runs/50631324610)) |
| 8 `faz-7/docs` — İngilizce çekirdek belgeler | ✔ [#77](https://github.com/Serhat-92/orbis/pull/77), [#78](https://github.com/Serhat-92/orbis/pull/78), [#79](https://github.com/Serhat-92/orbis/pull/79), [#80](https://github.com/Serhat-92/orbis/pull/80), [#81](https://github.com/Serhat-92/orbis/pull/81), [#82](https://github.com/Serhat-92/orbis/pull/82), [#83](https://github.com/Serhat-92/orbis/pull/83), [#86](https://github.com/Serhat-92/orbis/pull/86), [#87](https://github.com/Serhat-92/orbis/pull/87), [#88](https://github.com/Serhat-92/orbis/pull/88), [#89](https://github.com/Serhat-92/orbis/pull/89), [#90](https://github.com/Serhat-92/orbis/pull/90); kabul kanıtı: [plan](plans/faz-7.md#8-faz-7docs--kapsamlı-dokümantasyon) |
| G `faz-7/guide-feedback` — harici katkıcı geri bildirimi | karşılanmadı; 1.0.0 harici geri bildirim gelmeden çıktı, deneme açık ([deneme](contributor-trial.md)) |
| 9 `faz-7/closure` — v1.0.0 | ✔ [#131](https://github.com/Serhat-92/orbis/pull/131); PyPI'de [1.0.0](https://pypi.org/project/orbis-recon/1.0.0/) (2026-12-27) ([plan](plans/faz-7.md#9-faz-7closure--v100)) |

### v1.1 adayları (kod yok)

- **İç deneme bulguları (2026-12-26):** yapay zekâ ile yapılan ayrı bir iç deneme; harici
  katkıcı doğrulaması değildir (dal G açık kalır). 1.0'a alınmayanlar: B-02 rapor dili (bilinen
  sınır olarak kalır: raporlar ve bazı `orbis diff` metinleri yalnızca Türkçe), B-04, B-07,
  B-08, B-09, B-12, B-13, E-03–E-06, E-08, K-01–K-04, K-06. 1.0.0rc6'da düzeltilenler: B-01,
  B-03, B-05, B-06, B-10 (kod); B-11, K-05, E-01, E-02, E-07 (belge).
- **İngilizce arayüzde Türkçe kalan workflow metinleri:** bazı tablo başlıkları ve durum
  açıklamaları (ör. `ADIM`, `onay bekliyor`; 1.0.0'da bilinen sınır).
- **nmap NSE izin listesi:** ham argümanda yalnızca tek tek incelenmiş betik **adları** (ör.
  `--script http-headers`); kategori, joker karakter, mantıksal ifade ve dosya yolu kabul
  edilmez. Her ad için kapsam dışına bağlanmadığı ve hedef eklemediği kaynak koddan doğrulanır.

## Faz 6 (v0.6.0) durumu

Plan: [plans/faz-6.md](plans/faz-6.md).

| Dal | Durum |
|---|---|
| 1 `faz-6/plugin-api` — sürümleme, güven seviyeleri, yükleyici, CLI | ✔ ([#27](https://github.com/Serhat-92/orbis/pull/27)) |
| 2 `faz-6/sdk` — `orbis.sdk` ve plugin test standardı | ✔ ([#28](https://github.com/Serhat-92/orbis/pull/28)) |
| 3 `faz-6/template-docs` — şablon, rehber, `verified` kriterleri | ✔ ([#29](https://github.com/Serhat-92/orbis/pull/29)) |
| 4 `faz-6/community-adapters` — Subfinder, Nuclei (ayrı paketler) | ✔ ([#30](https://github.com/Serhat-92/orbis/pull/30), [#32](https://github.com/Serhat-92/orbis/pull/32)) |
| 5 `faz-6/isolation-research` — izolasyon ve imzalama raporu | ✔ ([#34](https://github.com/Serhat-92/orbis/pull/34); sertleştirme [#33](https://github.com/Serhat-92/orbis/pull/33)) |
| 6 `faz-6/closure` — kapanış ve v0.6.0 | ◐ (etiket bekliyor; 16.3 ilk madde harici doğrulama bekliyor) |

## Faz 5 (v0.5.0) durumu — tamamlandı

Plan ve bitti kontrolü: [plans/faz-5.md](plans/faz-5.md#faz-5-bitti-kontrolü-v050-kanıtla).

| Dal | Durum |
|---|---|
| 1 `faz-5/reports` — HTML ve JSON rapor | ✔ ([#20](https://github.com/Serhat-92/orbis/pull/20)) |
| 2 `faz-5/i18n` — Türkçe/İngilizce, CLI metin geçişi | ✔ ([#21](https://github.com/Serhat-92/orbis/pull/21)) |
| 3 `faz-5/tui-core` — Textual iskeleti | ✔ ([#22](https://github.com/Serhat-92/orbis/pull/22)) |
| 4 `faz-5/tui-screens` — ekranlar | ✔ ([#23](https://github.com/Serhat-92/orbis/pull/23)) |
| 5 `faz-5/tui-actions` — eylemler | ✔ ([#24](https://github.com/Serhat-92/orbis/pull/24)) |
| 6 `faz-5/closure` — kapanış ve v0.5.0 | ✔ (sürüm PR'ı) |

## Faz 4 (v0.4.0) durumu — tamamlandı

Plan: [plans/faz-4.md](plans/faz-4.md).

| Dal | Durum |
|---|---|
| 0 `faz-4/hardening` (Faz 3 artık riskleri R5, R13) | ✔ |
| 1 `faz-4/schema` — şema, güvenli yükleme, statik doğrulama, `workflow validate/show` | ✔ |
| 2 `faz-4/expressions` — yerleştirme, `when` (T7) | ✔ — `regex` operatörü bilinçli olarak yok (ReDoS; google-re2 eklenmedi) |
| 3 `faz-4/state` — çalışma/görev durumu (göç `0006`) | ✔ |
| 4 `faz-4/executor` — yürütme, onaylar, eşzamanlılık, yeniden deneme, devam ettirme (4–8) | ✔ |
| 5 `faz-4/approvals` | → 4'e birleştirildi |
| 6 `faz-4/concurrency` | → 4'e birleştirildi |
| 7 `faz-4/retry` | → 4'e birleştirildi |
| 8 `faz-4/resume` | → 4'e birleştirildi |
| 9 `faz-4/templates` — şablonlar, list/history, --dry-run, başarısızlık sorusu | ✔ |

### Faz 4 bitti tanımı

- [x] Bir aracın sonucuna bağlı sonraki işlem kontrollü şekilde gerçekleştirilebiliyor
  (`test_ek_d_pauses_for_approval_then_completes`, `test_for_each_only_in_scope_items`;
  lab: `test_web_recon_basic_end_to_end`).
- [x] Döngülü veya tip uyumsuz bir workflow yüklenirken reddediliyor
  (`test_cycle_rejected_and_named`, `test_type_mismatch_for_each`, `test_input_type_must_feed_target`).
- [x] `resume` tamamlanan görevleri tekrarlamadan devam ediyor (`test_resume_after_sigkill`).
- [x] Host başına eşzamanlılık sınırı testle doğrulanıyor (`test_host_limit_one_active_scan_per_host`).
- [x] Workflow içinde kod çalıştırma girişimleri (T7) reddediliyor: yükleme
  (`tests/security/test_workflow_load.py`), dilbilgisi ve yerleştirme
  (`tests/security/test_workflow_t7.py`, Hypothesis), yerleştirilen değerin CLI ile aynı
  doğrulamadan geçmesi (`test_injected_values_hit_adapter_validation`).

## Faz 3 (v0.3.0) durumu — tamamlandı

| Kapsam | Durum |
|---|---|
| Coverage kayıtları (Nmap, FFUF, WhatWeb) | ✔ `faz-3/coverage` — Nmap `scaninfo` tabanlı, host bazında; sonuç yürütme durumuna bağlı |
| Scan Diff Engine (bölüm 9) ve `orbis diff` | ✔ `faz-3/coverage` |
| Hostname ve HostnameResolution; DNSx adaptörü | ✔ `faz-3/dns` |
| Korelasyon Seviye 1 ve 2; birleştirme/ayırma; çelişki işaretleme | ✔ Seviye 1–2 `faz-3/dns`; birleştirme/ayırma ve çelişki işaretleme `faz-3/correlation` |
| Finding modeli, parmak izi ve durum yaşam döngüsü | ✔ `faz-3/findings` — kural dosyasıyla türetme; Seviye 3 benzer bulgu önerileri ☐ |
| DNS çözümleme farkında kapsam kontrolü (10.4) ve aday akışı (10.5) | ✔ `faz-3/dns` |
| `first_seen` / `last_seen` ve tarama geçmişi görünümleri | ◐ `orbis history`, `assets list` İlk/Son görülme sütunları, `assets show` kaynak taramaları; varlık bazlı zaman çizelgesi görünümü ☐ (Faz 5 TUI'ye ertelendi) |
| Rapora "Değişiklikler" bölümü (Ek E §4) | ✔ `chore/faz-3-gaps` — `diff --last 2` ile aynı çalışma eşleme |

### Faz 3 bitti tanımı (kapanış kontrolü, 2026-12-07)

- [x] Aynı lab hedefinin farklı zamanlardaki sonuçları `orbis diff` ile karşılaştırılabiliyor
  (`test_diff_cli`; gerçek araçlarla [demo.md](demo.md)).
- [x] Dar kapsamlı ikinci tarama kapsamadığı servisleri `UNVERIFIED` gösteriyor, hiçbir koşulda
  `REMOVED` göstermiyor (`test_narrow_rescan_unverified_never_removed`,
  `test_narrow_rescan_is_unverified_never_removed`; lab: `test_narrow_rescan_is_unverified_with_real_nmap`).
- [x] Başarısız/zaman aşımına uğramış tarama coverage sağlamıyor (`test_coverage_result`,
  uçtan uca `test_timed_out_rescan_gives_no_coverage`).
- [x] İki araçtan gelen aynı servis tek kayıt, iki kaynak
  (`test_nmap_and_whatweb_same_service_one_record_two_sources`).
- [x] Çelişen bilgi iki değeri de saklıyor ve işaretliyor (`test_product_conflict_flagged_nmap_preferred`,
  `test_conflict_priority_and_alternatives`).
- [x] Kapsam dışı IP'ye çözümlenen alan adına ağ taraması reddediliyor
  (lab: `test_out_of_scope_resolution_never_reaches_engine`).
- [x] Adaylar hiçbir tarama veya öneri girdisi olamıyor (`test_candidate_ip_never_reaches_execution_engine`,
  `test_candidates_never_feed_suggestions`).
- [x] Finding parmak izi, tekrar tespiti ve durum yaşam döngüsü; `false_positive` yeni taramada durum
  değiştirmiyor (`test_same_fingerprint_is_one_record_with_supports`,
  `test_status_lifecycle_is_recorded_and_audited`, `test_false_positive_is_sticky_and_needs_note`).
- [x] Normalizasyon Hypothesis testleri ve "kapsanmayan anahtar asla REMOVED olmaz" özellik testi
  (`tests/property/test_normalize_props.py`, `test_uncovered_never_removed`).
- [x] Her Finding → Observation → Evidence zinciri veri bütünlüğü testiyle doğrulanıyor
  (`test_every_finding_traces_to_evidence_chain`).

Risk durumu (R5, R13): [risks.md](risks.md).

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
- [x] Gerçek lab fixture'ları: Faz 2'den beri tüm çekirdek araçlar lab çıktısıyla (Nmap 7.993); 7.94/7.95 sentetik kaldı.
- [ ] Gerçek `sudo` ile iptal testi (CI'da sahte sudo ile test ediliyor; bkz. aşağıdaki not).
- [ ] ~~PyPI v0.1.0 yayını~~ → Faz 7 dal 7 (ilk yayın `1.0.0rc1`, TestPyPI); dağıtım adı `orbis-recon` olarak belirlendi.

### Not: sudo ve iptal

Platform yükseltilmiş sürece doğrudan sinyal gönderemeyebilir. İptalde SIGTERM `sudo`
sürecine gider; sudo bunu yükseltilmiş komuta iletir. SIGKILL ise iletilemez: araç
SIGTERM'i yok sayarsa root süreç yetim kalabilir. Bu nedenle `--sudo` yalnızca açık
etkileşimli onayla çalışır ve kalıcı çözüm olarak `setcap cap_net_raw,cap_net_admin+eip $(which nmap)`
önerilir.
