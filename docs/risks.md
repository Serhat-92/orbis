# Risk kaydı

Kaynak: proje tanıtımı v2.0, Bölüm 19. Her faz sonunda gözden geçirilir. Bu sürüm:
**v0.5.0 (Faz 5 sonu, 2026-12-12)**. Faz 5'in getirdiği iki risk (U1, U2) aşağıda; R5, R13 ve
W1 önceki fazlarda azaltıldı, durumları değişmedi. Diğerlerinin durumu tablodadır.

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

## W1 — Workflow, kapsam kontrolünü dolaylı yoldan atlatır (Faz 4, yeni)

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı** |

Otomasyon, bir adımın çıktısını sonrakinin girdisi yapar; kapsam dışı veya aday bir varlık,
kötü niyetli bir workflow dosyası ya da enjekte edilmiş bir girdi bu zincirle bir araca
ulaşabilirdi.

| Önlem | Durum | Kanıt |
|---|---|---|
| Yürütücü süreç başlatmaz, adaptör çağırmaz; her görev `ScanService` (girdi doğrulaması, kapsam kararı, IP sabitleme, önizleme) üzerinden | ✔ Mimari test: `workflow` paketi `execution`, `subprocess`, `eval` içe aktaramaz | `test_workflow_package_never_touches_execution` |
| `builtin/select` yalnızca bu çalışmanın taramalarından, yalnızca kapsam içi varlıkları seçer; adaylar asla | ✔ | `test_for_each_only_in_scope_items`, `test_out_of_scope_entities_are_never_selected` |
| Workflow dosyası güvenilmeyen girdi (T7): takma ad, etiket, ifade dili yok | ✔ | `tests/security/test_workflow_load.py`, `test_workflow_t7.py` (Hypothesis) |
| Yerleştirilen değer CLI ile aynı doğrulamadan geçer | ✔ `-oX …`, `;id`, `$(id)` hiçbir sürece ulaşmaz | `test_injected_values_hit_adapter_validation`, `test_injected_input_never_reaches_a_process` |
| Onaylanan komut = çalıştırılan komut | ✔ Farklıysa görev yeniden onaya döner | `test_ek_d_pauses_for_approval_then_completes` |
| MÜDAHALECİ adımlar toplu onayla geçemez | ✔ | `test_intrusive_cannot_be_approved_in_bulk_or_weakly` |
| Girdi kapsam kontrolü adımın portlarıyla | ✔ (sürüm demosunda bulunan hata düzeltildi) | `test_input_scope_check_uses_step_ports` |

## U1 — TUI'nin onay ve kapsam akışı CLI'dan ayrışır (Faz 5, yeni)

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı** |

İkinci bir arayüz, onay kurallarını (güçlü onay, sudo, kapsam reddi) kendi başına yeniden
uygularsa CLI ile farklı davranabilir ve bir güvenlik kapısı yalnızca birinde eksik kalabilir.

| Önlem | Durum | Kanıt |
|---|---|---|
| TUI depolama/yürütme/adaptör katmanlarına erişemez | ✔ | `test_tui_package_only_uses_core_services` |
| Her eylem CLI'nın servislerinden geçer (`app.actions` yalnızca istek kurar) | ✔ | `orbis/core/services/actions.py`; `ScanService.execute` güçlü onayı ve sudo onayını kendisi denetler |
| MÜDAHALECİ yalnızca yazılı metinle; workflow'da "tümü" kapsamaz | ✔ | `test_intrusive_requires_typed_strong_confirmation`, executor testleri |
| sudo TUI'den istenmez | ✔ | `test_sudo_is_never_requested_from_tui` |
| Kapsam dışı önizleme onaylanamaz; onay/ret audit'te | ✔ | `test_out_of_scope_preview_cannot_be_approved`, `test_decline_records_and_runs_nothing` |

## U2 — Hedef kaynaklı metin rapor veya terminal arayüzünü ele geçirir (T8, T9; Faz 5)

| | |
|---|---|
| Olasılık / Etki | Orta → **Düşük** / Yüksek |
| Durum | **Azaltıldı** |

Faz 5 hedef kaynaklı metni iki yeni yüzeye taşıdı: tarayıcıda açılan HTML rapor ve uzun
süre açık kalan bir TUI. Başlık/banner içine yerleştirilmiş HTML, Rich/Textual markup'ı, ANSI
veya OSC 52 (pano yazma) dizileri bu yüzeylerde etkin olabilirdi.

| Önlem | Durum | Kanıt |
|---|---|---|
| Rapor modeline giren her metin bir kez temizlenir ve maskelenir | ✔ | `orbis/reporting/model.py`, `test_masking_in_all_formats` |
| HTML: autoescape, sıkı CSP, JS yok, yalnızca güvenli göreli kanıt bağlantısı | ✔ | T8 testleri, Hypothesis (300 örnek) |
| TUI: her dış değer `plain()` (markup yok, kontrol dizileri atılır); DataTable/Tree hücreleri `Text` | ✔ | `test_t9_hostile_banner_and_title_stay_plain_on_every_screen`, `test_t9_live_output_is_plain_text` |
| Paylaşılabilir ekranda yerel yol sızmaz | ✔ | önizleme parametre açıklamaları kısaltılıyor (`test_dod_end_to_end_keyboard_only`) |

## Diğer riskler (özet)

| ID | Durum (v1.0.0rc2) |
|---|---|
| R1 Kapsam büyümesi | Faz kapıları uygulanıyor. Faz 4'te plan dalları 4–8 kullanıcı kararıyla tek dalda birleşti; birleştirme planda kayıtlı, ertelenenler (`--dry-run`, başarısızlık sorusu) sonraki dalda tamamlandı. |
| R2 Parser kırılması | Gerçek lab çıktılarıyla sürüm bazlı fixture'lar, golden testler, `doctor` sürüm kontrolü. |
| R3 Ayrışma | Önizleme, kanıt zinciri ve kapsam farkında diff teslim edildi; Faz 5'te aynı akış TUI'den yalnızca klavyeyle ve paylaşılabilir HTML/JSON raporla ([demo.md](demo.md)). |
| R4 Gobuster çıktısı | `text-fallback` olarak işaretli; FFUF öncelikli. |
| R6 Kötüye kullanım | İstismar modülü yok; varsayılan ret; onay; `init` kullanım beyanı. |
| R7 Kötü niyetli plugin | **Kısmen azaltıldı; kalan risk bilinçli olarak kabul edildi (v0.6.0).** Onaysız harici plugin kodu içe aktarılmaz; seviye kaynaktan, manifest beyanı yok sayılır; onay sürüme bağlı; yükleme sırasında süreç ve ağ yok (testli). README, rehber ve `plugin install` ekranında "plugin'ler kod çalıştırır" uyarısı. Onaylanan plugin hâlâ orbis ile aynı yetkide (T5). İzolasyon/imza: [araştırma raporu](research/plugin-isolation.md); ADR-013 (çıktı doğrulaması) ve ADR-012 (dosya özeti) **kabul edildi** (2026-12-16; Faz 7 dal 2'de uygulanacak); ADR-010/011 (plugin host + Linux sandbox) **Önerildi**, v1.1'e ertelendi. [ADR-009](adr/0009-plugin-trust-model.md) |
| R8 SQLite kilitleri | WAL; tek yazıcı. Workflow görevleri tek olay döngüsünde paralel çalışır, yazmalar `Database.write` ile sıralanır; eşzamanlılık testlerinde (aynı anda 3 tarama) kilit hatası yok. Stres testi (`faz-5/tui-actions`): ayrı bir Application arka planda workflow yürütürken TUI tüm ekranları sürekli okur; kilit hatası yok (`test_r8_tui_reads_while_workflow_runs_in_background`). Ayrı terminaldeki `resume`/`cancel` çalışma kilidiyle (flock) ayrışır. |
| R9 Root gereksinimi | Varsayılan profiller root istemez; yalnızca araç süreci `sudo` ile. |
| R10 Tek geliştirici | ADR'ler, roadmap, demo belgesi, faz planları ve bitti kontrolleri; CI her PR'da birim + lab entegrasyonu + rehber yürüyüşü + plugin yalıtım denetimi. Faz 6'da `verified` süreci tek bakımcının sürdürebileceği kadar küçük tutuldu (dosya özeti + inceleme anında attestation; ADR-012 taslağı). Artık risk: harici gözden geçirme yok; ilk harici katkı denemesi hazır ([contributor-trial.md](contributor-trial.md)), sonucu bekleniyor. |
| R11 TUI | **Azaltıldı.** Textual küçük sürümde sabit (8.2); TUI yalnızca servisler ve Event Bus üzerinden (mimari test, U1); uzun işler worker'larda; uçtan uca senaryo klavyeyle testli ve lab'da kayıtlı. Artık risk: Textual'ın ileriki küçük sürümlerine geçişte snapshot ve Pilot testleri değişiklikleri yakalar. |
| R12 Lisans | Araçlar paketlenmez; `docs/third-party.md`. Topluluk adaptörleri (Nuclei MIT, Subfinder MIT) yalnızca kurulu ikili dosyayı çağırır; plugin paketleri Apache-2.0. Nuclei lab şablonları depoya özgü (orbis yazdı); nuclei-templates deposu indirilmez ve paketlenmez. Public öncesi bağımlılık lisans listesi ayrıca gözden geçirilecek. |
| R13 Plugin üzerinden kapsam atlatma | **Kısmen azaltıldı (Faz 6 araştırması S2; Faz 7 dal 2).** Süreç içi bir plugin çalışma anında kapsam değerlendiricisini veya `CommandSpec`'i değiştirebilir; onay ekranındaki komutla çalışan komut ayrışabilir. Etki çok yüksek (yetkisiz hedef). **Kısmen azaltıldı (Faz 7 dal 2, ADR-013):** çekirdek her `CommandSpec`'i çalıştırmadan önce yeniden doğruluyor; kapsam kararı olmayan hedef, düşürülmüş risk, girdi dosyası bayrağı ya da yol değiştiren ortam değişkeni taşıyan komut çalışmıyor (`E2009`). Gözlemler de sınırlı. Kalan risk: süreç içi **kötü niyetli** plugin doğrulamayı da değiştirebilir; tam önlem ADR-010 (ayrı süreç, v1.1). |
| R14 Plugin bağımlılık ağacı (T12) | **Açık (Faz 6 araştırması S6; v1.0 sonrası).** Onay plugin sürümüne bağlı, bağımlılık ağacına değil; bir bağımlılığın yeni sürümü yeniden onay istemeden kod getirebilir. Faz 7 dal 2'de ADR-012'nin dosya özeti uygulandı: plugin'in kendi dosyaları değişirse `verified` düşer, onay yeniden istenir. **Açık:** bağımlılık ağacı kapsanmıyor; doğrudan bağımlılık sürümleri kayda henüz eklenmiyor (ADR-012'de isteğe bağlı). Tam çözüm plugin başına kilitli ortam, v1.0 sonrası. |
| R15 Araçların kendi ağ davranışı | **Belgelendi (Faz 6).** Harici araçlar plugin izolasyonundan bağımsız olarak dış servislere bağlanabilir (ör. nuclei'nin bağımlılığı cdncheck süreç başlarken Google DNS'e UDP `connect`). Önlem: zorunlu ağ kapatma bayrakları, IP sabitleme, ağsız test bekçisi (`tests/netguard.py`); kalan: kapatılamayan bu yoklama belgelendi, üst akıma bildirilmesi önerilir. |
| R16 TUI testlerinde ara sıra zamanlama hatası | **Bilinen sınır (Faz 7).** Üç TUI testi yük altında ya da CI'da tek seferlik kırıldı (`test_candidate_accept_and_wide_rule_confirmation`, `test_scope_check_from_screen`, `test_scan_detail_command_is_masked`); tek başına ve CPU aç bırakılmış denemelerde yeniden üretilemedi. **Kök neden açıklanamadı:** odak ve tuş olayları aynı sırayla işleniyor (Textual sürücüsü tuşu `run_coroutine_threadsafe` ile sonraki döngü turunda gönderir); tablonun arada yeniden doldurulması ya da Textual zamanlayıcısının takılması olası ama kanıtlanmadı. Önlem: tek `pilot.pause()`/`settle` + hemen `assert` yerine koşulla bekleme (`tests/tui_support.py`: `focus`, `wait_until`); zaman aşımında ileti beklenen koşulu ve son durumu (ekran, odak, worker'lar, kuyruk, testin kendi durumu) yazar. Ürün davranışını değil yalnızca testleri etkiler; testler karantinaya alınmaz. Dördüncü örnek (CI, `main` c8cbd77, Python 3.13): `test_workflow_start_approve_from_tui`, `w` → tek `settle` → `n` sonrası form açılmadı; son durum `ekran=Screen odak=DataTable#runs worker=[] kuyruk={}`. `n` uygulama düzeyinde bağlamadır ve **etkin sekmenin** `action_new`'ine gider; olası açıklama, `n`'nin sekme geçişi ve odak taşıması tamamlanmadan işlenmesi (kanıtlanmadı). Önlem: `show_tab` sekme etkin, yüklü ve odak ana tablodayken döner; zaman aşımı iletisi artık etkin sekmeyi ve son bildirimleri de yazar (yanlış sekmede işlenen `n` "Bu ekranda yeni kayıt oluşturulmaz." bildirimi bırakır). **Güncelleme (2026-12-23):** `test_scope_check_from_screen`'in nedeni bulundu ve ürün kodunda düzeltildi ([#116](https://github.com/Serhat-92/orbis/pull/116)): Textual sekme etkinleşme iletisini geç gönderebiliyor; geç gelen ileti `focus_main` ile odağı aynı sekmedeki `Input#target`'tan ana tabloya geri alıyordu (CI son durumu: `odak=DataTable#candidates`, worker ve kuyruk boş; yeni test bunu deterministik üretiyor). **Diğer örnekler için hâlâ açık:** `test_candidate_accept_and_wide_rule_confirmation` ve `test_scan_detail_command_is_masked` odağın zaten ana tabloda olmasını bekler; geç etkinleşme odağı oraya taşıdığı için bu neden onları açıklamaz. `test_workflow_start_approve_from_tui`'deki belirti (`n`'nin yanlış sekmede işlenmesi) de farklı. Bu üçünün aynı nedenden kırıldığı kanıtlanamadı. **Güncelleme (2026-12-26):** `test_scan_detail_command_is_masked`'in nedeni bulundu ve ürün kodunda düzeltildi (`fix/tui-late-tab-activation`): bırakılan sekmenin geç gelen etkinleşme iletisi odağı o sekmenin tablosuna veriyor, Textual odağı izleyip sekmeyi geri değiştiriyordu (CI: Scans açıkken `sekme=dashboard odak=DataTable#suggestions`; aynı son durum `main`'de #123 çalışmasında `test_late_tab_activation_does_not_steal_focus_within_the_tab`'de de görüldü). Artık etkin olmayan sekmenin iletisi işlenmez, gizli sekmeye odak verilmez ve odak sekme değiştirmez; üç yeni test düzeltmeden önce deterministik olarak düşüyordu. `test_workflow_start_approve_from_tui`'deki belirti (`n`'nin yanlış sekmede işlenmesi) bununla uyumlu ama kanıtlanmadı; `test_candidate_accept_and_wide_rule_confirmation` hâlâ açık. |
