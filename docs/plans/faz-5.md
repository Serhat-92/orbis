# Faz 5 planı — Raporlama ve TUI (v0.5.0)

Durum: **tamamlandı** (v0.5.0, 2026-12-12; bitti kontrolü aşağıda). Kaynak: proje tanıtımı v2.0, 16.3 Faz 5; 5.10 (raporlama), 6.3
(etkileşim katmanı), 6.4 (Application Core ve olay sistemi), 12.4 (TUI taslağı), 12.7
(erişilebilirlik, yerelleştirme), 13.2 (T4, T8, T9), ADR-004 (önce CLI, sonra TUI).
Spec tahmini: 8–10 hafta. Bu plan: **~9 hafta**.

## Amaç ve sınır

Platformun kullanıcı deneyimini görsel olarak tamamlamak: paylaşılabilir HTML ve aktarılabilir
JSON rapor, Türkçe/İngilizce arayüz ve **aynı Application Core servisleri** üzerine kurulu bir
Textual TUI. ADR-004 gereği TUI'de iş mantığı olmaz: TUI CLI'yı alt süreç olarak çağırmaz,
servisleri doğrudan kullanır ve olay akışına abone olur (6.3).

Faz 5'te **yok**: plugin SDK ve topluluk adaptörleri (Faz 6), Replay Mode, AI (Faz 7),
korelasyon Seviye 3 önerileri (Faz 7).

## Faz 4'ten ve risk kaydından devralınanlar

| Kayıt | Faz 5'teki karşılığı |
|---|---|
| Faz 3: "varlık bazlı zaman çizelgesi görünümü → Faz 5 TUI" (roadmap) | `faz-5/tui-screens`: Assets ekranında varlık zaman çizelgesi (ilk/son görülme, hangi taramalar) |
| R11 (TUI beklenenden uzun sürer) | CLI zaten tam; TUI ekranları ayrı dallarda, her dalın sonunda kullanılabilir bir durum. İş mantığı yasağı testle zorlanır (aşağıda). |
| R8 (SQLite kilitleri): planlanan stres testi yazılmadı | `faz-5/tui-actions`: TUI okurken arka planda tarama/workflow yazarken stres testi (`database is locked` yok) |
| Spec 6.4 olay tablosu: `workflow.task_state_changed`, `scope.candidate_found`, `asset.created/updated` yayınlanmıyor (yalnızca denetim kaydına yazılıyor) | `faz-5/tui-core`: bu olaylar Event Bus'a da yayınlanır; TUI ekranları olaylarla güncellenir |
| Spec 6.3 çıkış kodları: `4` kullanıcı iptali, `5` araç bulunamadı. Faz 4'te workflow `5` = onay bekliyor, `130` = iptal kullanıldı | `faz-5/i18n` (CLI metin geçişi): çıkış kodları spec'e hizalanır; değişiklik CHANGELOG'da "kırıcı değişiklik" olarak belirtilir |
| Spec 6.3: `--quiet`; 12.7: `--no-color` (yalnızca `NO_COLOR` ortam değişkeni destekleniyor) | `faz-5/i18n` |
| Kullanıcının beklediği `report generate --output`, `--diff`, `--since` henüz yok (yalnızca `--format`, `--name`) | `faz-5/reports`: `--output` ve `--diff`; `--since` (tarih filtresi) bu dalda değil, ihtiyaç doğarsa ayrı iş |
| R5/R13 küçük artık riskleri, `retry.on: NETWORK`, host sınırında CIDR çakışması | Faz 5 kapsamı dışı; risk kaydında kalır |

## Dallar (bağımlılık sırasıyla)

```text
1 reports ──────────────────────────────────────────────┐
2 i18n ──► 3 tui-core ──► 4 tui-screens ──► 5 tui-actions ┴──► 6 closure (v0.5.0)
```

`reports` bağımsızdır (CLI ve TUI ortak kullanır). `i18n`, TUI metinlerinin baştan çevrilebilir
yazılması için TUI'den önce gelir: TUI'yi önce yazıp sonra metinleri çıkarmak iki kat iş olur.

---

### 1. `faz-5/reports` — HTML ve JSON rapor

**Kapsam**
- Ortak rapor veri modeli (`ReportModel`): bugünkü Markdown bağlamı bir Pydantic modele
  çıkarılır; Markdown, HTML ve JSON aynı modelden üretilir. Markdown çıktısı değişmez (golden).
- **HTML:** Jinja2 `autoescape=True`; tek dosya; satır içi CSS; JavaScript yok; sıkı
  `Content-Security-Policy` meta etiketi (`default-src 'none'; style-src 'unsafe-inline';
  img-src data:`); harici kaynak yok. Bölümler Ek E ile aynı: özet, varlıklar, bulgular,
  değişiklikler, çalıştırılan komutlar, kanıt bağlantıları, çelişki ve UNVERIFIED işaretleri,
  workflow özeti. Yazdırmada okunur (`@media print`). Renk tek başına bilgi taşımaz
  (✔ ⚠ ✖ NEW, metin etiketleri).
- **JSON:** kararlı şema, `schema_version`, Pydantic'ten üretilen JSON Schema dosyası
  (`docs/schemas/report-v1.json`), kanıt yolları ve SHA-256 özetleri.
- Maskeleme (T6) üç formatta da.
- CLI: `orbis report generate --format md|html|json`, `--output <yol>` (rapor yine
  `reports/` altında üretilir; `--output` ek bir kopya yazar, var olan dosyanın üzerine yazmaz),
  `--diff ESKİ YENİ` (Değişiklikler bölümü için açık karşılaştırma).

**Kabul kriterleri**
- **Faz 5 DoD 3:** HTML'de XSS testi (T8) geçer: `<script>`, `<img onerror>`, `javascript:` URL,
  HTML içeren başlık/banner kaçışlanır; Hypothesis: rastgele hedef kaynaklı metin hiçbir zaman
  etkin etiket veya öznitelik oluşturmaz.
- CSP meta etiketi var; çıktıda dış `src`/`href` yok.
- JSON şemaya göre doğrulanır; boş workspace raporu üç formatta da üretilir.
- Gerçek bir lab workspace'inden üretilen HTML örneği `docs/examples/` altında.

**Tahmin:** 1,5 hafta. **Riskler:** Markdown'un bugünkü bağlamını modele taşırken çıktının
değişmesi → mevcut rapor testleri ve yeni golden dosya korur.

### 2. `faz-5/i18n` — Türkçe/İngilizce ve CLI metin geçişi

**Kapsam**
- `gettext` altyapısı (`orbis/locale/<dil>/LC_MESSAGES/orbis.po`), `_()` işaretlemesi; dil seçimi:
  `ORBIS_LANG` > `orbis config set ui.language` > sistem dili > `tr`.
- Mevcut CLI kullanıcı metinlerinin çıkarılması ve İngilizce çevirisi. **Kod, log ve hata kodları
  İngilizce kalır** (12.7); kullanıcıya gösterilen açıklamalar çevrilir. Denetim günlüğü olay
  adları değişmez.
- Knowledge Base (hata açıklamaları, parametre açıklamaları) için dil desteği: Türkçe tam,
  İngilizce en azından hata kodları.
- CLI geçişi: `--quiet`, `--no-color`, spec 6.3 çıkış kodları (workflow `5`/`130` → `4`, onay
  bekliyor için ayrı kod belgelenir).

**Kabul kriterleri**
- `ORBIS_LANG=en orbis …` ana komutlarda İngilizce; çevrilmemiş metin testi (her `_()` dizgisi
  iki dilde var).
- Çıkış kodları spec 6.3 tablosuyla aynı (tablo testi).

**Tahmin:** 1,5 hafta. **Riskler:** metin çıkarmanın test beklentilerini kırması → testler dil
sabitlenerek (`ORBIS_LANG=tr`) çalışır.

### 3. `faz-5/tui-core` — Textual iskeleti

**Kapsam**
- Bağımlılık: `textual` (MIT). `orbis tui` komutu.
- Uygulama iskeleti: üst bar (workspace, mod, saat), sekmeler (D/A/S/W/F/R/?), alt durum çubuğu,
  `?` yardım ekranı (tüm kısayollar), tema (açık/koyu, `NO_COLOR`).
- Servis köprüsü: TUI yalnızca `Application` servislerini ve Event Bus'ı kullanır. Olaylar
  (`scan.*`, `workflow.task_state_changed`, `asset.*`, `scope.candidate_found`,
  `approval.requested`) Textual mesajlarına çevrilir; servis çağrıları iş parçacığı/asyncio
  sınırına dikkat edilerek yapılır.
- Eksik olayların yayınlanması (devralınanlar tablosu).
- **T9:** dış veriyi gösteren her bileşen düz metin (`Text`, markup kapalı) kullanır; mevcut
  `sanitize_text` ile kontrol karakterleri ve kaçış dizileri temizlenir.

**Kabul kriterleri**
- Mimari test: `orbis/tui` paketi `orbis.storage`, `orbis.execution`, `orbis.adapters`,
  `orbis.parsers`, `sqlalchemy`, `subprocess` içe aktaramaz (Faz 4'teki workflow testi deseni).
- Pilot testi: uygulama açılır, sekmeler klavyeyle gezilir, `?` ekranı kısayolları listeler.

**Tahmin:** 1,5 hafta. **Riskler:** Textual sürüm değişiklikleri → sürüm sabitlenir; asyncio
döngüsü ile senkron servislerin etkileşimi → uzun işler `run_worker` ile.

### 4. `faz-5/tui-screens` — ekranlar (okuma)

**Kapsam**
- **Dashboard:** workspace özeti, son taramalar, çalışan işler, öneriler.
- **Workspaces:** listele, seç, oluştur; **Scope:** kurallar, `scope check`, adaylar.
- **Assets:** ağaç (host → servis → endpoint), kapsam durumu (✔ / ? aday), çelişki ⇄, bulgu ⚠,
  son diff'te NEW / CHANGED / UNVERIFIED işaretleri; ayrıntı paneli ve kaynaklar;
  **varlık zaman çizelgesi** (Faz 3'ten devralınan).
- **Scans:** geçmiş, ayrıntı, ham çıktı yolu, komut. **Findings:** liste, ayrıntı, kanıt zinciri.
- **Workflows:** şablonlar, çalışmalar, görev durumları. **Reports:** üretilmiş raporlar.
- **Settings:** yapılandırma (yalnızca izinli anahtarlar), dil, tema, araç sağlığı (doctor).

**Kabul kriterleri**
- Her ekran için pilot testi (sahte araçlarla doldurulmuş workspace) ve snapshot testi.
- Kötü niyetli banner/başlık (ANSI, OSC 52, `[bold]` markup) ekranlarda düz metin görünür (T9).

**Tahmin:** 2 hafta.

### 5. `faz-5/tui-actions` — eylemler

**Kapsam**
- TUI içinden tarama başlatma: aynı önizleme paneli (komut, parametre açıklamaları, kapsam
  kararı, risk) ve onay; MÜDAHALECİ için güçlü onay; `sudo` gerektirenler TUI'de engellenir
  ve CLI'ya yönlendirilir (ayrıcalık yükseltme açık terminal etkileşimi ister).
- Canlı log ve ilerleme paneli (`scan.output_line`, `scan.progress`), iptal (süreç grubu).
- Workflow: şablon seçip girdilerle başlatma, risk özeti, görev onayı / reddi / "tümü",
  devam ettirme ve iptal.
- Aday kararları (kabul/ret), çelişki çözümü, bulgu durumu değişikliği, rapor üretme.
- R8 stres testi: TUI okurken arka planda workflow çalışır.

**Kabul kriterleri**
- **Faz 5 DoD 1:** pilot ile uçtan uca senaryo: workspace oluştur → kapsam ekle → tarama
  önizle/onayla → öneriyi çalıştır → bulguyu işaretle → rapor üret; terminalde komut yazmadan.
- **Faz 5 DoD 4:** aynı senaryo yalnızca klavye girdisiyle (fare olayı yok).
- İptal sonrası alt süreç kalmaz; dış veri her yerde düz metin.

**Tahmin:** 2 hafta. **Riskler:** onay akışlarının CLI ile ayrışması → onay mantığı zaten
serviste (`PreparedScan`, yürütücü); TUI yalnızca gösterir ve kararı servise iletir.

### 6. `faz-5/closure` — kapanış ve v0.5.0

**Kapsam:** 16.3 bitti kontrolü (kanıtla), TUI ve HTML rapor için uçtan uca demo (lab),
risk kaydı gözden geçirmesi, README/CHANGELOG/roadmap, sürüm PR'ı, `v0.5.0` etiketi.

**Tahmin:** 0,5 hafta.

---

## TUI test stratejisi

| Katman | Araç | Ne kanıtlar |
|---|---|---|
| Ekran davranışı | Textual `App.run_test()` + `Pilot` (`press`, `click` yerine yalnızca tuş) | Sekme gezinme, formlar, onay akışları, klavye ile tam kullanım (DoD 4) |
| Görünüm | snapshot testleri (`pytest-textual-snapshot`, SVG) | Ekran düzeni ve işaretlerin (✔ ⚠ NEW ⇄) kazara değişmemesi; golden dosyalar gözden geçirilerek güncellenir |
| İş mantığı yok | AST mimari testi + kod incelemesi | TUI paketi depolama/yürütme/adaptör katmanlarını içe aktaramaz; her eylem bir servis çağrısıdır (DoD 2) |
| Güvenlik (T9) | kötü niyetli fixture'larla pilot testleri | ANSI/OSC/markup içeren dış veri ekranda düz metin |
| Uçtan uca | sahte araçlar; lab'da demo | DoD 1; gerçek araçlarla lab demosu kapanışta |

Pilot testleri sahte araçlarla ve belgelendirme aralıklarıyla (192.0.2.0/24) çalışır; hiçbir
test gerçek bir araç başlatmaz. Lab testleri yalnızca lab hedeflerine.

## Faz 5 bitti kontrolü (v0.5.0, kanıtla)

| Bitti tanımı (spec 16.3) | Sonuç | Kanıt |
|---|---|---|
| Kullanıcı terminalden ayrıntılı komut yazmadan bir workspace'i baştan sona yönetebiliyor | ✔ | `test_dod_end_to_end_keyboard_only` (workspace oluştur → kapsam → tarama önizle/onayla → öneri → bulgu → rapor, sahte araçlarla); gerçek araçlarla lab kaydı: [demo.md](../demo.md#v050-aynı-keşif-tuiden-yalnızca-klavyeyle) ([#24](https://github.com/Serhat-92/orbis/pull/24)) |
| TUI ve CLI aynı servisleri kullanıyor; TUI'de iş mantığı bulunmuyor (kod incelemesi) | ✔ | Mimari test `test_tui_package_only_uses_core_services` (`orbis/tui` depolama, yürütme, adaptör, parser, SQLAlchemy, subprocess içe aktaramaz); her eylem `app.actions` → CLI'nın kullandığı servis. Kapanış kod incelemesi: TUI'de kalan tek karar (bekleyen görevlerin seçimi) `ActionService.decline_waiting`'e taşındı; kalan dallanmalar sunum (stil, sayaç) ve kullanıcının seçimine göre ekran akışıdır |
| HTML raporda XSS testi (T8) geçiyor | ✔ | `test_hostile_text_in_every_field_is_escaped` (`<script>`, `<img onerror>`, `javascript:`, HTML başlık, `</style>`, meta refresh, her metin alanında), Hypothesis `test_target_text_never_creates_active_markup` (300 örnek), CSP ve harici kaynak taraması ([#20](https://github.com/Serhat-92/orbis/pull/20)); demo raporu tarayıcıda: betik 0, kaynak 0 |
| TUI tamamen klavyeyle kullanılabiliyor | ✔ | DoD senaryosu yalnızca `press` ile, fare olayı sayacı 0; her sekme ana tablosuna odaklanır; `?` ekranı tüm bağlamaları listeler (`test_keyboard_navigation_help_and_theme`) |

Spec kapsam maddeleri: Textual TUI (Dashboard, Assets, Scans, Workflows, Findings, Reports,
Settings; ek olarak Scope) ✔ · canlı log ve ilerleme ✔ · TUI içinden önizleme ve onay ✔ · HTML
rapor (tek dosya, CSP, autoescape) ✔ · JSON dışa aktarma ✔ · Türkçe/İngilizce arayüz ✔.

**Plandan sapmalar (PR'larda gerekçeli):** TUI snapshot'ları `pytest-textual-snapshot` yerine
aynı çizimden düz metin (yeni bağımlılık yok, okunur diff); TUI'den workspace oluşturma
okuma dalından eylem dalına alındı; TUI'de `--raw-args` ve `sudo` yok (bilinçli: açık terminal
etkileşimi).

## Faz 5 bitti tanımı → dallar (plan)

| Bitti tanımı (16.3) | Dal | Kanıt (planlanan) |
|---|---|---|
| Kullanıcı terminalden ayrıntılı komut yazmadan bir workspace'i baştan sona yönetebiliyor | 4, 5 | uçtan uca pilot senaryosu |
| TUI ve CLI aynı servisleri kullanıyor; TUI'de iş mantığı bulunmuyor (kod incelemesi) | 3 (+ her TUI dalı) | AST mimari testi + PR incelemesi |
| HTML raporda XSS testi (T8) geçiyor | 1 | T8 testleri + Hypothesis |
| TUI tamamen klavyeyle kullanılabiliyor | 3, 5 | yalnızca tuşla pilot senaryosu; `?` ekranı |

Spec'in kapsam maddelerinden: Türkçe/İngilizce arayüz (2), canlı log ve ilerleme (5), TUI
içinden önizleme ve onay (5), HTML/JSON (1).

## Zaman

| Dal | Tahmin |
|---|---|
| 1 reports | 1,5 hf |
| 2 i18n | 1,5 hf |
| 3 tui-core | 1,5 hf |
| 4 tui-screens | 2 hf |
| 5 tui-actions | 2 hf |
| 6 closure | 0,5 hf |
| **Toplam** | **~9 hafta** |

## Faz geneli riskler

| Risk | Önlem |
|---|---|
| TUI'ye iş mantığı sızması (ADR-004) | AST mimari testi her dalda; eylemler yalnızca servis çağrısı |
| Terminal kaçış dizisiyle ekran/pano ele geçirme (T9) | düz metin bileşenleri, `sanitize_text`, kötü niyetli fixture testleri |
| HTML raporda XSS (T8) | autoescape, CSP, JS yok, Hypothesis |
| Çeviri eksikleri | çevrilmemiş dizgi testi; varsayılan dil Türkçe |
| R8: TUI + arka plan yazmaları | stres testi (5) |

## İlk dal

`faz-5/reports` bağımsızdır ve açılmaya hazırdır.
