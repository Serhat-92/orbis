# Faz 4 planı — Workflow Engine (v0.4.0)

Durum: **plan** (kod yok). Kaynak: proje tanıtımı v2.0, Bölüm 11 (workflow), 13.2 (T7),
16.3 Faz 4, Ek D (tam örnek). Spec tahmini: 8–10 hafta. Bu plan: **~11 hafta** (aşağıda neden).

## Amaç ve sınır

Araçlar arasında kontrollü, devam ettirilebilir otomasyon. Workflow, doğrudan CLI kullanımına
göre **hiçbir doğrulamayı atlamaz**: her görev `ScanService.prepare` (kapsam, girdi doğrulama,
önizleme kaydı) ve `execute` yolundan geçer. Workflow dosyaları güvenilmeyen girdi kabul edilir
(paylaşılır, indirilir): `eval`/`exec` yok (ADR-006, T7).

Faz 4'te **yok**: TUI (Faz 5), plugin SDK (Faz 6), Nuclei, uzak yürütme, zamanlanmış
çalıştırma.

## Mevcut temel (Faz 2–3'ten)

| Parça | Yer | Faz 4'teki rolü |
|---|---|---|
| Bildirimsel filtre (`eq`, `in`, `contains` …) | `workflow/filters.py` | `builtin/select`, `when` |
| Öneri motoru (v1) | `workflow/suggestions.py`, `rules/suggestions.yaml` | `builtin/select` aynı kapsam kuralını kullanır: yalnızca `in_scope`, adaylar asla |
| Adaptör manifestleri (risk, test türü, timeout) | `adapters/*/manifest.yaml` | risk özeti, onay kapısı, timeout üst sınırı |
| Önizleme + kapsam + denetim | `core/services/scan.py` | her görev bu yoldan geçer |
| Coverage + diff | `intelligence/` | `builtin/report` → `diff_with_previous` |
| Tek yazıcı SQLite (WAL) | `storage/database.py` | paralel görevlerde yazma sıralaması (R8) |

## Dallar (bağımlılık sırasıyla)

```text
1 schema ─┬─► 2 expressions ─┐
          └─► 3 state ───────┴─► 4 executor ─┬─► 5 approvals ─┐
                                              ├─► 7 retry ─────┼─► 6 concurrency ─► 8 resume ─► 9 templates
                                              └────────────────┘
0 hardening (Faz 3 artık riskleri) — bağımsız, herhangi bir zamanda
```

---

### 1. `faz-4/schema` — şema, yükleme ve statik doğrulama

> **Durum: tamamlandı.** Plandan farklar: manifestlerde `consumes`/`produces` zaten vardı;
> yeni alan eklenmedi, tip kontrolü bu sözcüklerle ve küçük bir uyumluluk tablosuyla
> (`workflow/types.py`; seçilen `service` → `web_service`) yapıldı. `${…}` başvurularının
> biçim ve kapsam kontrolü (yalnızca nokta yolu) bu dala çekildi; yerleştirme dal 2'de.
> Spec'in Ek D örneği YAML 1.1'de `on:` anahtarı yüzünden bozuluyordu; yükleyici `on/off/yes/no`
> değerlerini bool saymaz.

**Kapsam**
- Pydantic modelleri (`extra="forbid"`): `Workflow`, `Input`, `Step`, `Retry`, `Settings`;
  Ek D'deki tüm alanlar (`needs`, `for_each`, `when`, `approval`, `timeout`, `retry`,
  `on_failure`, `min_platform`).
- Yükleme: `yaml.safe_load` + boyut/derinlik sınırı; `min_platform` kontrolü.
- Statik doğrulama: bilinmeyen `needs`, döngü (Kahn/DFS; döngüdeki adımları adıyla raporla),
  `uses` adaptörü/builtin'i var mı, `produces`/`consumes` tip uyumu (adaptör manifestine
  `produces` alanı eklenir: nmap → `service`, whatweb → `technology`, ffuf → `endpoint`;
  `builtin/select` → girdi tipini korur), `timeout` ≤ manifest `max_timeout`.
- Risk özeti: en yüksek risk, gerekli test türleri, onay gerektiren adımlar (Ek D'deki metin).
- CLI: `orbis workflow validate <dosya>`, `orbis workflow show <dosya>` (yalnızca özet;
  hiçbir şey çalıştırmaz).

**Kabul kriterleri**
- Döngülü workflow `E7xxx` ile reddedilir ve döngüyü adlandırır.
- Tip uyumsuz `for_each` (ör. `endpoint` bekleyen adıma `service` listesi) reddedilir.
- Yazım hatalı alan (`aprovall`) reddedilir.
- Ek D örneği geçer; risk özeti Ek D'deki çıktıyla aynı bilgiyi verir.

**Tahmin:** 1,5 hafta. **Riskler:** tip sistemini aşırı genelleştirmek (yalnızca 4 tip:
`network_target`, `service`, `endpoint`, `technology` + `profile`/`string` girdileri);
manifeste alan eklemek mevcut adaptör testlerini etkiler (göç gerekmez, manifest sürümü artar).

### 2. `faz-4/expressions` — değişken yerleştirme, koşullar, regex (T7)

> **Durum: tamamlandı (regex hariç).** `google-re2` incelendi: BSD lisanslı; Python
> 3.12–3.14 için Linux x86_64/aarch64 (glibc), macOS arm64 ve Windows tekerlekleri var;
> Alpine (musl) ve Intel macOS için tekerlek yok (kaynaktan derleme: C++ araç zinciri, RE2,
> Abseil); tip saplamaları yok. **Karar (2026-12-07): `regex` operatörü Faz 4'te yok.** Ek D ve
> planlanan üç şablon yalnızca `eq`/`in` kullanıyor; operatör açık bir hata mesajıyla reddedilir.
> İhtiyaç doğarsa (ör. Faz 6 plugin'leri) yeniden değerlendirilir.

**Kapsam**
- `${inputs.x}`, `${item.alan}`, `${steps.id.alan}` için katı dilbilgisi (elle yazılmış küçük
  ayrıştırıcı; nokta yolu dışında hiçbir şey yok: aritmetik, indeks, çağrı, filtre yok).
- Yerleştirilen değer argv'ye girmeden önce adaptörün normal girdi doğrulamasından geçer
  (hedef → `classify_target` + kapsam; profil → manifest profilleri).
- `when: {step, status, has_results}` bildirimsel koşulu.
- `regex` operatörü: zaman sınırlı motor gerekir (Python `re` geri izlemeli, ReDoS).
  Seçenek: `google-re2` (BSD-3, doğrusal zaman). Lisans ve tekerlek (wheel) kontrolü bu dalda
  yapılır; uygun değilse `regex` operatörü Faz 4'te **yok** sayılır ve belgelenir.

**Kabul kriterleri**
- T7: `${__import__('os')}`, `${inputs.x.__class__}`, `{{ }}`/Jinja, `!!python/object` YAML
  etiketleri, `$(…)`/backtick içeren değerler yüklemede veya yerleştirmede reddedilir
  (güvenlik testi + Hypothesis ile rastgele girdi: ayrıştırıcı ya reddeder ya da yalnızca
  izinli yolu döndürür).
- Yerleştirilen kapsam dışı değer, doğrudan CLI'daki ile aynı hata koduyla reddedilir.

**Tahmin:** 1 hafta. **Riskler:** RE2 tekerleği tüm hedef platformlarda yoksa regex ertelenir.

### 3. `faz-4/state` — çalışma ve görev durumu

> **Durum: tamamlandı.** Plandan farklar: `REJECTED` (kapsam reddi) ayrı bir son durum olarak
> eklendi; `INTERRUPTED` doğrudan `RUNNING`'e dönemez, önce onaya döner. Ayna, işlem içinde
> commit'ten önce yazılır: yazılamazsa geçiş geri alınır. Kaynak dosya doğrulamadan sonra
> değişmişse çalışma hiç başlatılmaz.

**Kapsam**
- Göç `0006`: `workflow_runs` (id, kısa kimlik `R-0001`, workflow id/sürüm, dosya SHA-256,
  girdiler, durum, zamanlar) ve `workflow_tasks` (adım id, `for_each` öğe anahtarı, durum,
  deneme sayısı, bağlı tarama kısa kimliği, hata nedeni).
- Görev durum makinesi (11.6): `PENDING → WAITING_DEPS → AWAITING_APPROVAL → RUNNING →
  COMPLETED | FAILED | TIMEOUT | CANCELLED | DECLINED | SKIPPED | BLOCKED | INTERRUPTED`;
  geçiş tablosu saf fonksiyon, geçersiz geçiş hata.
- Her geçişte DB + `workflows/runs/<id>/state.json` (atomik yazma: geçici dosya + `rename`).
- Workflow dosyasının çalışma anındaki kopyası run dizinine yazılır (sonradan değişse de
  resume aynı tanımı kullanır).

**Kabul kriterleri**
- Geçersiz geçişler reddedilir (tablo testi + Hypothesis: rastgele geçiş dizisi hiçbir zaman
  tanımsız duruma varmaz).
- `state.json` ile DB her geçişten sonra tutarlı; yarım yazılmış `state.json` oluşmaz.
- Göç öncesi otomatik yedek korunur (`test_migrations.py`).

**Tahmin:** 1 hafta. **Riskler:** iki kaynak (DB + JSON) arasında tutarsızlık → DB tek doğru
kaynak, JSON yalnızca insan/kurtarma için ayna.

### 4. `faz-4/executor` — yürütücü (4–8 birleştirildi)

> **Durum: tamamlandı.** Ayrıca ertelenen: başarısız görevde etkileşimli "yeniden dene / atla /
> durdur" sorusu (şimdilik `on_failure` politikası uygulanır) ve "tümünü onayla" seçiminin
> devam ettirmeler arasında saklanması → `faz-4/templates` (CLI cilası).
>
> **Plan güncellemesi (2026-12-10).** Kullanıcı kararıyla 4 (yürütme), 5 (onaylar),
> 6 (eşzamanlılık), 7 (yeniden deneme) ve 8 (devam ettirme) tek dalda yapılır; aşağıdaki
> bölümlerin kapsam ve kabul kriterleri bu dalındır. 9 (`faz-4/templates`) ayrı kalır.
>
> Bu dalda netleşen tasarım kararları (planda eksikti):
> - **Onay ile çalıştırma arasında komut değişmez.** Onay için `prepare` dry-run önizlemesi
>   alınır; argv (tarama dizini yolu `<workdir>` ile değiştirilmiş) ve kapsam kararları göreve
>   ve denetim günlüğüne yazılır. Çalıştırırken gerçek `prepare` yapılır ve argv onaylanan ile
>   birebir karşılaştırılır; farklıysa (ör. DNS değişti, sabitlenen IP farklı) görev çalışmaz,
>   yeniden onaya döner.
> - **Görev verileri kalıcı** (göç `0007`): `for_each` öğesi, adım çıktısı (seçilen öğeler,
>   tarama kimliği), onaylanan önizleme, onay yolu ve çalışan aracın süreç grubu kimliği.
>   Devam ettirmede yarım kalan aracın süreç grubu, komut satırı doğrulanarak sonlandırılır.
> - **Başka terminalden `cancel`:** çalışmayı yürüten süreç kilit dosyasındaki pid ile bulunur
>   (komut satırı `orbis` mi diye doğrulanarak) ve SIGTERM alır; çalışmıyorsa durum doğrudan
>   `CANCELLED` olur.
> - **Host sınırı anahtarı** taramanın hedefidir (sabitlenmişse IP). CIDR ile o aralıktaki bir
>   IP'nin çakışması tespit edilmez; belgelenir.
> - **`retry.on: NETWORK`:** araçlardan güvenilir bir ağ hatası sinyali yok; yüklemede uyarı
>   verilir, şimdilik tetiklenmez.
> - **Ertelenen:** `workflow run --dry-run` (`for_each` öğeleri çalışma anında belli olduğundan
>   yalnızca ilk düzey önizlenebilir) → `faz-4/templates`.

**Kapsam**
- Topolojik sırada tek tek yürütme; `for_each` ile görev çoğaltma (öğe anahtarı kararlı:
  servis anahtarı / URL).
- `builtin/select`: envanterden seçim; **yalnızca `in_scope`** (adaylar ve kapsam dışı asla),
  öneri motorunun kapsam kontrolüyle aynı fonksiyon.
- `builtin/report`: `ReportService` (+ `diff_with_previous`: Faz 3 çalışma eşlemesi).
- Görev → `ScanRequest` → `ScanService.prepare/execute`; tarama kısa kimliği göreve bağlanır;
  gözlemler/korelasyon/bulgular mevcut yoldan.
- CLI: `orbis workflow run <dosya> --input target=…` (önce özet + tek onay), `--dry-run`
  (tüm görevlerin önizlemesi, hiçbir şey çalışmaz).

**Kabul kriterleri**
- **Faz 4 DoD 1:** lab'a karşı Nmap → `select` (HTTP) → her HTTP servisi için WhatWeb; ikinci
  adımın girdisi yalnızca birinci adımın kapsam içi sonucudur (entegrasyon testi).
- Kapsam dışına çözümlenen bir öğe görevde `REJECTED` olur, süreç başlamaz (sayan motorla test,
  `test_candidate_ip_never_reaches_execution_engine` deseni).
- Workflow'dan çalıştırılan komutun argv'si, aynı girdiyle CLI'dan önizlenenle birebir aynı.

**Tahmin:** 2 hafta. **Riskler:** `select` sonuçlarının çalışma anında değişmesi (önceki
taramalardan gelen eski veri) → `from: <adım>` yalnızca o adımın bu çalışmadaki taramalarının
gözlemlerini kullanır.

### 5. `faz-4/approvals` — onay kapıları

**Kapsam**
- `auto` (yalnızca PASİF ve AKTİF-HAFİF adımlarda geçerli; daha yüksek riskte yüklemede hata),
  `required`, `by_risk` (varsayılan: AKTİF ve üstü onay ister).
- `MÜDAHALECİ` adımlar tanımdan bağımsız her zaman etkileşimli onay ister.
- `for_each` için "tümünü onayla" (yalnızca o adımın o çalışmadaki öğeleri).
- Etkileşimsiz mod: `AWAITING_APPROVAL`'da duraklar; `orbis workflow approve <run> <görev>`
  ve `decline`; her karar denetim günlüğüne.

**Kabul kriterleri**
- `approval: auto` yazılmış MÜDAHALECİ adım yine onay ister (güvenlik testi).
- Etkileşimsiz çalışma onay gerektiren adımda durur, süreç başlatmaz; `approve` sonrası
  devam eder.

**Tahmin:** 1 hafta. **Riskler:** onay ekranının uzun `for_each` listelerinde okunmaz olması →
özet + `--details`.

### 6. `faz-4/concurrency` — DAG, paralel dallar, hız sınırları

**Kapsam**
- asyncio zamanlayıcı: bağımlılığı tamamlanan görevler paralel; sınırlar: global 3 süreç,
  host başına 1 aktif tarama, workflow `settings.max_parallel`.
- Hız: profillerin araç bayraklarına eşlemesi (11.5 tablosu) manifestlerde zaten var;
  testle sabitlenir.
- SQLite: paralel görevlerin yazmaları `Database.write` (tek yazıcı) üzerinden sıralanır.

**Kabul kriterleri**
- **Faz 4 DoD 4:** aynı hosta yönelik dört görev, sahte yavaş araçla; aynı anda en fazla bir
  tanesinin çalıştığı zaman damgalarıyla doğrulanır; global sınır da ayrıca test edilir.
- Paralel çalışmada `database is locked` hatası oluşmaz (stres testi).

**Tahmin:** 1,5 hafta. **Riskler:** R8 (SQLite kilitleri); asyncio iptali ile süreç grubu
sonlandırmanın etkileşimi (Faz 1 `leader_exit` dersleri).

### 7. `faz-4/retry` — yeniden deneme ve hata politikası

**Kapsam**
- `retry.on`: yalnızca `TIMEOUT`, adaptörün geçici saydığı çıkış kodları, ağ hataları;
  üstel bekleme (`backoff_seconds`, üst sınır).
- `REJECTED`, `DECLINED`, doğrulama hataları **asla** yeniden denenmez (yüklemede de reddedilir).
- `on_failure: stop` → bağımlılar `BLOCKED`; `continue` → bağımsız dallar sürer.
- Başarısız görevde KB açıklaması, ham çıktı ve stderr korunur; CLI: yeniden dene / atla / durdur.

**Kabul kriterleri**
- `retry.on: [REJECTED]` yüklemede reddedilir; zaman aşımına uğrayan görev en fazla
  `max_attempts` kez denenir; her deneme ayrı tarama kaydıdır (kanıt kaybolmaz).
- Yeniden denenen zaman aşımı görevinin coverage'ı `partial` kalır (Faz 3 kuralı).

**Tahmin:** 0,5–1 hafta.

### 8. `faz-4/resume` — devam ettirme

**Kapsam**
- Başlangıçta yarım çalışma tespiti: `RUNNING` görevler `INTERRUPTED` (yarım tarama sonucu
  güvenilmez; coverage `partial`).
- `orbis workflow resume <run-id>`: `COMPLETED` görevler tekrar çalışmaz; `INTERRUPTED`
  görevler kullanıcı onayıyla yeniden çalışır; workflow tanımı run dizinindeki kopyadan.
- Kilit dosyası: aynı çalışma iki süreçte aynı anda devam ettirilemez.

**Kabul kriterleri**
- **Faz 4 DoD 3:** sahte araçlarla çalışan bir workflow süreci `SIGKILL` ile öldürülür;
  `resume` sonrası tamamlanmış görevlerin araçları tekrar başlatılmaz (sayan sahte araç),
  kalanlar tamamlanır.
- Dosya değiştirilmiş olsa da resume eski tanımı kullanır ve kullanıcıyı uyarır.

**Tahmin:** 1,5 hafta. **Riskler:** öldürülen süreçten kalan yetim araç süreçleri → süreç grubu
kimliği run durumuna yazılır, resume önce temizler.

### 9. `faz-4/templates` — şablonlar, geçmiş, belgeler

> **Durum: tamamlandı.** Plandan farklar: şablonlar `min_platform` taşımaz ve Nmap kullananlar
> `ports` girdisi alır (port kurallı kapsamlar için); `web-recon-basic` lab testi önceki dalda
> eklenmişti, burada pakettaki şablona geçirildi ve diğer iki şablonun lab testleri eklendi.
> v0.4.0 sürümü ayrı bir sürüm PR'ında yapılacak (v0.3.0'daki gibi); `docs/demo.md`'nin workflow
> bölümü de o PR'da, lab'a karşı gerçek çıktıyla yazılacak.

**Kapsam**
- 3 şablon: `web-recon-basic` (Ek D), `quick-inventory` (yalnızca servis keşfi + rapor),
  `dns-recon` (DNSx → aday listesi; tarama yok).
- `orbis workflow list | history | status <run>`; rapora workflow çalışma özeti.
- Lab entegrasyon testi: `web-recon-basic` uçtan uca (onaylar `--yes` ile).
- `docs/workflows.md`, `docs/demo.md` güncellemesi, CHANGELOG, v0.4.0.

**Kabul kriterleri**
- Üç şablon `validate` ile geçer ve lab'da çalışır (CI).
- Faz 4 DoD'nin tamamı (aşağıdaki tablo) testle kanıtlı.

**Tahmin:** 1 hafta.

### 0. `faz-4/hardening` — Faz 3 artık riskleri (bağımsız)

> **Durum: tamamlandı.** Plandan farklar: 429 için lab'da her zaman 429 döndüren bir yol
> kullanıldı (çalışmalar arasında açılıp kapanan hız sınırı lab dosyalarını test içinden
> değiştirmeyi gerektirirdi); "sonraki çalışmada UNVERIFIED" kısmı gerçek FFUF çıktısıyla birim
> testinde. DNS rebinding, CoreDNS'te güvenilir biçimde zamanlanamadığı için çözücüsü kontrol
> sonrası değişen birim testiyle; CoreDNS'li lab testi sabitlenmiş isteğin doğruluğunu sınar.
> WhatWeb ve Gobuster SNI ayarlayamaz: https'te sabitleme yerine başlamadan hemen önce yeniden
> kontrol.

**Kapsam**
- R5: FFUF/httpx çıktısındaki hata sayaçları > 0 ise coverage `partial` (kısmen başarısız ama
  0 ile çıkan tarama yanlış `REMOVED` üretmesin).
- R13: web araçlarında IP sabitleme (çözümlenen IP'ye istek + `Host` başlığı) veya en azından
  istek anında yeniden kapsam kontrolü; DNS rebinding lab senaryosu (CoreDNS ile değişen yanıt).

**Kabul kriterleri**
- Lab: hız sınırlamalı (429) yolda FFUF taraması `partial` coverage üretir; ikinci çalışmada
  o yollar `UNVERIFIED`.
- Lab: kontrol ile istek arasında yanıtı değişen ad için web aracı kapsam dışı IP'ye bağlanmaz.

**Tahmin:** 1 hafta. Workflow otomasyonu taramaların sayısını artıracağı için 4. daldan önce
bitirilmesi önerilir.

---

## Faz 4 bitti tanımı → görevler

| Bitti tanımı (16.3) | Dal | Kanıt (planlanan test) |
|---|---|---|
| Bir aracın sonucuna bağlı sonraki işlem kontrollü şekilde gerçekleştirilebiliyor | 4, 5 | lab: Nmap → select → WhatWeb; kapsam dışı öğe `REJECTED`, süreç yok; onay kapısı |
| Döngülü veya tip uyumsuz bir workflow yüklenirken reddediliyor | 1 | döngü ve tip testleri (`workflow validate`) |
| Çalışan bir workflow süreci öldürüldüğünde `resume` ile tamamlanan görevler tekrarlanmadan devam ediyor | 3, 8 | `SIGKILL` + resume + sayan sahte araç |
| Host başına eşzamanlılık sınırı testle doğrulanıyor | 6 | zaman damgalı eşzamanlılık testi |
| Workflow içinde kod çalıştırma girişimleri (T7) reddediliyor | 1, 2 | güvenlik testleri + Hypothesis |

Spec'in Faz 4 kapsamındaki diğer maddeler: bildirimsel filtre dili (2), `for_each` (4), paralel
dallar (6), yeniden deneme (7), workflow geçmişi ve 3 şablon (9).

## Zaman

| Dal | Tahmin |
|---|---|
| 0 hardening | 1 hf |
| 1 schema | 1,5 hf |
| 2 expressions | 1 hf |
| 3 state | 1 hf |
| 4 executor | 2 hf |
| 5 approvals | 1 hf |
| 6 concurrency | 1,5 hf |
| 7 retry | 0,5–1 hf |
| 8 resume | 1,5 hf |
| 9 templates | 1 hf |
| **Toplam** | **~11 hafta** (2 ve 3 paralel yürütülürse ~10) |

Spec 8–10 hafta öngörüyor; fark, Faz 3'ten devreden iki artık risk (0) ve resume'un süreç
yönetimiyle birlikte ele alınmasıdır.

## Faz geneli riskler

| Risk | Önlem |
|---|---|
| Workflow kapsam kontrolünü dolaylı yoldan atlatır (yeni R) | Görev yalnızca `ScanService` üzerinden çalışır; motor `ExecutionEngine`'i doğrudan çağıramaz (Ruff banned-api ile workflow paketinden `execution` içe aktarımı yasaklanır). |
| T7: workflow dosyasıyla kod çalıştırma | `safe_load`, katı yerleştirme dilbilgisi, `eval` yok; güvenlik testleri her dalda. |
| R8: paralel yazmada SQLite kilitleri | tek yazıcı; stres testi (6). |
| Otomasyonun hedefi ezmesi | global/host sınırları, profil hızları, onay kapıları varsayılan `by_risk`. |
| Kapsam büyümesi (R1) | Tam DAG koşulları (`when`) yalnızca Ek D'deki biçim; genel ifade dili yok. |

## İlk dal

`faz-4/hardening` ve `faz-4/schema` birbirinden bağımsızdır ve ikisi de açılmaya hazırdır.
Öneri: önce `faz-4/schema` (kritik yol), `faz-4/hardening` ise 4. daldan önce.
