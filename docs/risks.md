# Risk kaydı

Kaynak: proje tanıtımı v2.0, Bölüm 19. Her faz sonunda gözden geçirilir. Bu sürüm:
**v0.3.0 (Faz 3 sonu, 2026-12-07)**. Aşağıda yalnızca Faz 3'ün sorumlu olduğu iki risk
ayrıntılıdır; diğerlerinin durumu tablodadır.

## R5 — Diff yanlış "kaldırıldı" sonucu verir

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Büyük ölçüde azaltıldı**; bilinen bir artık risk var (aşağıda) |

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

**Artık risk.** Araç kendi içinde kısmen başarısız olup 0 ile çıkarsa (ör. FFUF bağlantı
hataları, hız sınırlama/429, WAF), coverage `complete` sayılır ve bulunamayan yollar
`REMOVED` görünebilir. Öneri (Faz 4 veya sonrası): FFUF/httpx çıktısındaki hata
sayaçlarını coverage sonucuna yansıtmak (`errors > 0` → `partial`).

## R13 — Kenar durumlarında kapsam kontrolü atlatılır (DNS, yönlendirme)

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı**; web araçlarında DNS yeniden çözümleme artık riski var |

**Önlemlerin gerçek durumu**

| Planlanan önlem | Durum | Kanıt |
|---|---|---|
| 10.4: ağ düzeyi işlemde ad → çözümlenen IP de kapsamda olmalı | ✔ Kapsam içi ad kapsam dışı IP'ye çözümlenirse tarama reddedilir; Execution Engine'e hiç ulaşılmaz, hiçbir süreç başlamaz. | `test_out_of_scope_resolution_never_reaches_engine` (lab, CoreDNS) |
| Belirli çözücü | ✔ `dns.resolver` ile (dnspython); sistem çözücüsüne dokunulmaz. | `scope/resolver.py`, `test_resolver.py` |
| CNAME zinciri | ✔ Zincirin sonu kapsam dışıysa uyarı. | `test_dnsx_resolves_links_and_flags` |
| Önizleme ile yürütme arası (TOCTOU) | ◐ Nmap'te kapsam kontrolünde çözümlenen IP'ler argv'ye sabitlenir (`pin_resolved_ips`). | `test_ip_pinning.py` |
| 10.5: adaylar | ✔ Keşfedilen kapsam dışı ad/IP `candidate`; hiçbir öneri veya taramanın girdisi olamaz. | `test_candidate_ip_never_reaches_execution_engine`, `test_candidates_never_feed_suggestions` |
| Yönlendirme takibi varsayılan kapalı | ✔ WhatWeb `--follow-redirect=never`; FFUF `-r`, httpx `-fr/-fhr`, Gobuster `-r` yasak bayrak. Yönlendirme hedefi yalnızca kaydedilir, otomatik taranmaz. | `adapters/*/manifest.yaml`, `test_forbidden_raw_flags`, `test_whatweb_aggression_risk_and_redirects` |
| DNS araçları | ✔ DNSx yalnızca çözücüye sorgu gönderir (`contacts_target: false`); hedefe paket göndermediği lab testinde doğrulanır. | `test_dnsx_resolves_links_and_flags` |

**Artık risk.** Web araçları (FFUF, WhatWeb, httpx, Gobuster) bir ad içeren URL'yi kendileri
yeniden çözümler; kapsam kontrolü ile istek arasında DNS yanıtı değişirse (DNS rebinding)
kapsam dışı bir IP'ye istek gidebilir. Nmap'teki IP sabitlemenin web araçlarına uygulanması
(ör. `Host` başlığıyla IP URL'si) Faz 4 planında ayrı bir görev olarak yer alır.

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
