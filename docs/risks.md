# Risk kaydı

Kaynak: proje tanıtımı v2.0, Bölüm 19. Her faz sonunda gözden geçirilir. Bu sürüm:
**v0.3.0 (Faz 3 sonu, 2026-12-07)**; R5 ve R13 `faz-4/hardening` dalında güncellendi. Aşağıda yalnızca Faz 3'ün sorumlu olduğu iki risk
ayrıntılıdır; diğerlerinin durumu tablodadır.

## R5 — Diff yanlış "kaldırıldı" sonucu verir

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı**; küçük artık risk (aşağıda) |

**Önlemlerin gerçek durumu**

| Planlanan önlem | Durum | Kanıt |
|---|---|---|
| Coverage modeli | ✔ Her adaptör, hedef başına ne kontrol ettiğini kaydeder (Nmap: XML `scaninfo`'daki gerçek port listesi, host bazında; FFUF/Gobuster: wordlist SHA-256; WhatWeb: agresiflik; httpx: tam URL; DNSx: kayıt türleri). | `intelligence/coverage.py`, `test_coverage.py` |
| Coverage yürütme sonucuna bağlı | ✔ Zaman aşımı/iptal → `partial`, başarısız → `failed`; yalnızca `complete` kaldırma yargısına izin verir. Yanıt vermeyen IP hedefi `failed`. | `test_coverage_result`, `test_timed_out_rescan_gives_no_coverage` (uçtan uca) |
| `UNVERIFIED` statüsü | ✔ Kapsanmayan her şey `UNVERIFIED`; `REMOVED` yalnızca aynı kontrol (aynı port, aynı wordlist) tamamlandıysa. | `test_diff.py`, `test_diff_flow.py` |
| Özellik tabanlı test | ✔ "Kapsanmayan anahtar asla REMOVED olmaz" (300 örnek), "yeni coverage yoksa hiçbir şey kaldırılmaz", "NEW eski coverage ister", "kendisiyle diff değişmez". | `tests/property/test_diff_props.py` |
| Laboratuvar senaryosu | ✔ Gerçek Nmap ile dar ikinci tarama → `UNVERIFIED` (CI); gerçek Nmap+WhatWeb+FFUF demosu: `/admin` gerçekten silindi → `REMOVED`, durdurulan SSH dar taramada → `UNVERIFIED`. | `test_narrow_rescan_is_unverified_with_real_nmap`, [demo.md](demo.md) |
| Çalışma eşleme | ✔ `diff --last 2` araç+hedef bazında eşler (önceden farklı araçların taramaları kıyaslanabiliyordu). | `test_last_runs_pairs_same_tool_and_targets` |
| Rapor tutarlılığı | ✔ Envanter tablolarında son çalışmada `REMOVED`/`UNVERIFIED` olan satırlar işaretlenir. | `test_report_marks_stale_inventory` |
| Kısmen başarısız ama 0 ile çıkan araç | ✔ (`faz-4/hardening`) FFUF: son `Errors: N` > 0 veya bir 429 → `partial`; 429 hiçbir zaman endpoint değil (tüm profillerde `-mc` 429 içerir). Gobuster: stderr'de `[ERROR]` → `partial`. httpx/WhatWeb: yanıt vermeyen hedef → `failed`. Lab'da gerçek örnek: FFUF 10/10 istek hatası, çıkış 0, sonuç yok. | `tests/unit/test_partial_coverage.py`, lab: `test_rate_limited_path_makes_ffuf_coverage_partial` |

**Artık risk (küçük).** Gobuster'ın çalışma ortası hata biçimi ikilideki biçim dizelerinden
alındı; lab'da üretilemedi (fixture sentetik). WAF'ın 200 ile "engellendi" sayfası döndürmesi
gibi araç dışı başarısızlıklar tespit edilemez; bunlar için `-ac` (auto-calibration) veya
manuel inceleme gerekir.

## R13 — Kenar durumlarında kapsam kontrolü atlatılır (DNS, yönlendirme)

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı**; SNI desteklemeyen araçlarda https için dar bir pencere kalır |

**Önlemlerin gerçek durumu**

| Planlanan önlem | Durum | Kanıt |
|---|---|---|
| 10.4: ağ düzeyi işlemde ad → çözümlenen IP de kapsamda olmalı | ✔ Kapsam içi ad kapsam dışı IP'ye çözümlenirse tarama reddedilir; Execution Engine'e hiç ulaşılmaz, hiçbir süreç başlamaz. | `test_out_of_scope_resolution_never_reaches_engine` (lab, CoreDNS) |
| Belirli çözücü | ✔ `dns.resolver` ile (dnspython); sistem çözücüsüne dokunulmaz. | `scope/resolver.py`, `test_resolver.py` |
| CNAME zinciri | ✔ Zincirin sonu kapsam dışıysa uyarı. | `test_dnsx_resolves_links_and_flags` |
| Önizleme ile yürütme arası (TOCTOU) | ✔ Nmap: çözümlenen IP'ler argv'ye sabitlenir. Web araçları (`faz-4/hardening`): FFUF ve httpx IP + `Host` + `-sni`; WhatWeb ve Gobuster http'de IP + `Host`. Sabitlenemezse süreç başlamadan hemen önce kapsam ve DNS yeniden kontrol edilir; yanıt değiştiyse tarama başlamaz. Sonuçlar ada geri çevrilir. | `test_ip_pinning.py`, `tests/unit/test_web_pinning.py`, lab: `test_web_tool_pinned_to_lab_ip_and_stored_by_name` |
| 10.5: adaylar | ✔ Keşfedilen kapsam dışı ad/IP `candidate`; hiçbir öneri veya taramanın girdisi olamaz. | `test_candidate_ip_never_reaches_execution_engine`, `test_candidates_never_feed_suggestions` |
| Yönlendirme takibi varsayılan kapalı | ✔ WhatWeb `--follow-redirect=never`; FFUF `-r`, httpx `-fr/-fhr`, Gobuster `-r` yasak bayrak. Yönlendirme hedefi yalnızca kaydedilir, otomatik taranmaz. | `adapters/*/manifest.yaml`, `test_forbidden_raw_flags`, `test_whatweb_aggression_risk_and_redirects` |
| DNS araçları | ✔ DNSx yalnızca çözücüye sorgu gönderir (`contacts_target: false`); hedefe paket göndermediği lab testinde doğrulanır. | `test_dnsx_resolves_links_and_flags` |

**Artık risk (küçük).** WhatWeb ve Gobuster TLS SNI ayarlayamadığı için https adları
sabitlenmez; yeniden kontrol pencereyi milisaniyelere indirir ama kapatmaz. Aynı durum bir
taramada birden çok ad (tek Host başlığı) ve httpx'e URL değil yalın ad verildiğinde geçerli.
Bu durumlarda önizlemede uyarı gösterilir; tam sabitleme için FFUF/httpx tercih edilebilir.

## Diğer riskler (özet)

| ID | Durum (v0.3.0) |
|---|---|
| R1 Kapsam büyümesi | Faz kapıları uygulanıyor; Faz 3 küçük dallarla (coverage, dns, correlation, findings, gaps) kapandı. |
| R2 Parser kırılması | Gerçek lab çıktılarıyla sürüm bazlı fixture'lar, golden testler, `doctor` sürüm kontrolü. |
| R3 Ayrışma | Önizleme, kanıt zinciri ve kapsam farkında diff teslim edildi ([demo.md](demo.md)). |
| R4 Gobuster çıktısı | `text-fallback` olarak işaretli; FFUF öncelikli. |
| R6 Kötüye kullanım | İstismar modülü yok; varsayılan ret; onay; `init` kullanım beyanı. |
| R7 Kötü niyetli plugin | Faz 6. |
| R8 SQLite kilitleri | WAL; tek yazıcı (`Database.write`). Workflow paralelliği Faz 4'te yeniden değerlendirilecek. |
| R9 Root gereksinimi | Varsayılan profiller root istemez; yalnızca araç süreci `sudo` ile. |
| R10 Tek geliştirici | ADR'ler, roadmap, demo belgesi. |
| R11 TUI | Faz 5. |
| R12 Lisans | Araçlar paketlenmez; `docs/third-party.md`. |
