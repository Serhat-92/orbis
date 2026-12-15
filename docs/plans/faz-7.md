# Faz 7 planı — Profesyonel ürün (v1.0.0)

Durum: **plan** (kod yok). Kaynak: proje tanıtımı v2.0, 16.3 Faz 7; 5.7 (Knowledge Base),
5.9 (Replay Mode), 5.13 (AI katmanı), 6.1 (mimari ilkeler), 8.2 (korelasyon seviyeleri),
18.5 (sürümleme ve yayın); `docs/research/plugin-isolation.md` ve ADR-010…013 (**Önerildi**).

## Amaç ve sınır

Platformu, uzun vadeli ve kararlı bir açık kaynak ürününe dönüştürmek. **v1.0.0 kriteri
(spec):** "Plugin API ve workspace veri şeması için geriye dönük uyumluluk taahhüdü
verilebilecek olgunluk."

- **Kapsam içi (16.3):**
  - Replay Mode
  - tam Knowledge Base (tüm desteklenen parametreler, çeviriler)
  - korelasyon Seviye 3 önerileri
  - isteğe bağlı yerel AI entegrasyonu
  - performans (büyük workspace'ler)
  - kararlı plugin API ve veri şeması taahhüdü
  - kapsamlı dokümantasyon
  - kararlı sürüm ve yayın süreçleri
- **Bu planın önerisi:** v1.0.0'ın **zorunlu** parçası kararlılık taahhüdü ve onu koruyan testler.
  - Replay (en küçük işe yarar sürüm), KB, Seviye 3, performans ve yayın süreci v1.0 kapsamında.
  - **Yerel AI** ve **plugin host'u (ADR-010/011)** v1.0 sonrasına (v1.1+) bırakılır.
  - Gerekçeler aşağıda; **kararlar bakımcının** (en sondaki liste).

## Bugünkü durum (v0.6.0) ve devralınanlar

| Konu | Durum | Faz 7 için anlamı |
|---|---|---|
| Ham çıktı | Değişmez (6.1/4); `Evidence.path`, `sha256`, `size` saklanıyor | Replay'in temel garantisi zaten var |
| Gözlemler | Her gözlem `parser_id` (`nmap_xml@1`) taşıyor | Replay eski/yeni sürümü ayırt edebilir |
| Parser kaydı | Her parser'ın yalnızca tek sürümü yüklü | Replay için eski sürümün de çalıştırılabilir kalması gerekir |
| Workspace şeması | Alembic, 7 göç; `test_migrations.py` | Uyumluluk için "eski workspace aç" testleri eksik |
| Plugin API | `plugin_api` "1", `orbis.sdk` yüzeyi, SDK001–SDK014 | Yüzey anlık görüntüyle dondurulmamış |
| CLI | Çıkış kodları 0–6 (spec 6.3), `test_exit_codes.py`; `--json` çıktısı var | `--json` için yayımlanmış şema yok |
| JSON rapor | `docs/schemas/report-v1.json`, testte doğrulanıyor | Yalnızca ekleme kuralı yazılı değil |
| KB | 6 araç, 92 parametre girdisi; hepsi Türkçe; spec 5.7'deki alanların bir kısmı | "Tam KB" ve çeviri işi büyük |
| Korelasyon | Seviye 1–2 var; Seviye 3 yok | Yeni gözlem nitelikleri (sertifika/gövde/favicon özeti) gerekir |
| Plugin izolasyonu | Araştırma + ADR-010…013 (Önerildi) | v1.0 öncesi hangisi? (aşağıda) |
| Harici katkı (16.3 Faz 6) | **Bekliyor** ([contributor-trial.md](../contributor-trial.md)) | Geri bildirim gelince ayrı bir dal |
| Bilinen | TUI testinde 1/430 nedeni bulunamamış başarısızlık (#35) | Teşhis mesajları hazır; olursa ele alınır |

---

## v1.0.0'da "kararlı" ne demek?

### Uyumluluk taahhüdü verilenler (v1.x boyunca)

| Yüzey | Taahhüt | Koruyan test (dal 1) |
|---|---|---|
| **`plugin_api` "1" ve `orbis.sdk`** | `orbis.sdk.__all__` içindeki adlar ve imzalar v1.x boyunca kaldırılmaz, anlamı değişmez; yalnızca **ekleme**. Kaldırma, `plugin_api` "2" ve en az bir küçük sürüm boyunca kullanımdan kalkma uyarısı demek (18.5). Manifest şeması v1'e yalnızca isteğe bağlı alan eklenir. | `tests/compat/test_sdk_surface.py`: `__all__` ve her adın imzasının (`inspect.signature`) altın kopyası; ekleme serbest, silme/değiştirme kırılır. SDK001–SDK014 sözleşme testleri. `plugin-manifest-v1.json` anlık görüntüsü (yalnızca ekleme). v1.0'da yazılmış örnek plugin'ler (WhatWeb SDK örneği, şablon, Nuclei, Subfinder) her sürümde `orbis plugin test`'i geçer |
| **Workspace şeması** | v0.6+ ile oluşturulmuş bir workspace v1.x'te açılır ve otomatik göç edilir (göç öncesi yedek). Geri göç (downgrade) desteklenmez. | `tests/compat/workspaces/`: her sürümden (0.6.0, 1.0.0 …) dondurulmuş küçük workspace'ler. Test her birini açar, göç ettirir; envanter, bulgu ve rapor sorgularını çalıştırır |
| **CLI çıkış kodları** | 0–6'nın anlamı değişmez; yeni kod yalnızca eklenir | `test_exit_codes.py` + kod listesinin anlık görüntüsü |
| **CLI `--json` çıktıları** | Seçili komutlar için yayımlanmış JSON şeması (`docs/schemas/cli-*.json`): `scan`, `history`, `assets list`, `findings list`, `scope check`, `plugin list`, `workflow status`. Alan yalnızca eklenir | Her komutun `--json` çıktısı şemaya karşı doğrulanır; şemalar anlık görüntü |
| **JSON rapor şeması** | `report-v1.json`'a yalnızca isteğe bağlı alan eklenir; kırıcı değişiklik `report-v2` | Mevcut doğrulama + şemanın anlık görüntüsü (alan silme/tip değiştirme yakalanır) |
| **Hata kodları** | `E####` kodlarının anlamı değişmez | KB `errors.yaml` kod listesi anlık görüntüsü |

### Taahhüt verilmeyenler

- İnsan okunur CLI çıktısı, TUI düzeni ve kısayollar.
- HTML/Markdown rapor görünümü, KB metinleri.
- `orbis.sdk` dışındaki tüm Python modülleri (`orbis.core`, `orbis.storage` …).
- Workspace dizin düzeninin iç ayrıntıları (yalnızca göç garantisi var).

Bu liste `docs/stability.md` olarak yayımlanır; README'den bağlanır.

---

## Plugin izolasyonu: v1.0 öncesi ve sonrası (öneri; kararı bakımcının)

| ADR (Önerildi) | Öneri | Gerekçe |
|---|---|---|
| **ADR-013** — çekirdek plugin çıktısını doğrular | **v1.0 öncesi** (dal 2) | Ucuz (≈1 hafta). Kapsam güvencesi (tek kapı) v1.0'ın en önemli vaadi; dürüst plugin hatası kapsam dışına çıkamamalı. Plugin API'sini değiştirmez |
| **ADR-012** — `verified` dosya özeti + inceleme anında attestation | **v1.0 öncesi** (dal 2) | ≈1 gün. İlk `verified` kaydından önce olmalı; kayıt biçimi v1.0'da sabitlenir |
| **ADR-010** — plugin host (ayrı süreç, JSON-RPC) | **v1.0 sonrası (v1.1)**. Koşul: v1.0'da sözleşme buna **hazır** olacak (aşağıda) | Büyük iş; bugün community plugin sayısı küçük. Asıl güvenlik kazancı ADR-011 ile gelir |
| **ADR-011** — izin bildirimi + Linux sandbox | **v1.0 sonrası (v1.1)**, ADR-010 ile birlikte. İzin alanı manifest şemasına **v1.0'da isteğe bağlı** olarak eklenebilir (yalnızca gösterim) | Şema eklemesi geriye uyumlu; uygulama sonra |

**"Host'a hazır" sözleşme (v1.0'da, dal 2):** `plugin_api` 1'in belgesine şu madde yazılır ve test
edilir: "plugin kodu ayrı bir süreçte çalıştırılabilir". Pratikte:

- `build()`/`parse()` girdileri ve çıktıları serileştirilebilir olmalı.
- Paylaşılan süreç durumuna güvenilmemeli.
- Bunu denetleyen yeni bir sözleşme kuralı (**SDK015**) eklenir: `CommandSpec` ve gözlemler
  JSON'a gidip gelebilmeli.

Böylece ADR-010 v1.1'de `plugin_api` "1"i kırmadan gelir.

**Bu öneri hangi tehdidi azaltır, hangisini azaltmaz:**
- ADR-013: dürüst hatayla kapsam dışına çıkmayı azaltır. Süreç içi kötü niyetli plugin'i
  durdurmaz (R13).
- ADR-012: değiştirilmiş kurulumu yakalar; incelenen kodun kötülüğünü yakalamaz.
- ADR-010 ve ADR-011'in ertelenmesi, T5'in (S1, S3, S5) v1.0'da **açık kalması** demek. README
  ve rehberdeki uyarı bunu söylüyor.

---

## Yerel AI: zorunlu mu, sonraya mı? (öneri: **v1.0 sonrası**)

Spec 5.13 AI'ı "isteğe bağlı, çekirdeğin parçası değil" bir modül olarak tanımlıyor ve 16.3
"isteğe bağlı yerel AI entegrasyonu" diyor. Önerim: **v1.0'ın zorunlu parçası olmasın; v1.1+'da
ayrı paket (`orbis-ai`, plugin benzeri) olarak gelsin.** Gerekçeler:

1. **Kararlılık taahhüdüyle çelişir.** AI arayüzleri (model API'leri, istem biçimleri) hızlı
   değişiyor; v1.0'da taahhüt edilecek bir yüzey olmamalı.
2. **Güvenlik sınırları altyapı ister.** 5.13'ün kesin sınırları şunlar: araç çalıştıramaz,
   kapsama varlık ekleyemez, veri varsayılan olarak dışarı çıkmaz, yerel model öncelikli. Ayrıca
   yeni bir tehdit var: **araç çıktısından gelen istem enjeksiyonu**. Bir banner ya da sayfa
   başlığı modele talimat olarak ulaşabilir; T9'un AI karşılığı. Bunlar ADR-013 benzeri bir "AI
   çıktısı güvenilmezdir" sözleşmesi ve kendi tehdit modeli gerektirir.
3. **Tek bakımcı kapasitesi** v1.0'ın zorunlu işlerine (kararlılık, replay, KB, performans)
   yetmeli.

**v1.0'da yapılacak tek şey (kod yok, dal 8'de belge):**
- AI modülü için bir ADR taslağı: sınırlar, veri akışı, onay, yerel model.
- `orbis.ai` diye bir yüzey **açılmaması**.

**Sınır:** AI v1.1'e kalırsa spec'in 16.3 Faz 7 maddesi "kapsam dışı bırakıldı (karar)" olarak
raporlanır.

---

## Replay Mode: en küçük işe yarar sürüm

**Amaç (5.9):** ham çıktıyı hedefi yeniden taramadan yeni bir parser sürümüyle işlemek; eski
gözlemleri silmeden yenileriyle karşılaştırmak.

**En küçük işe yarar sürüm (dal 3):**

```
orbis replay <tarama> [--parser nmap_xml@2]    # ham çıktıyı yeniden ayrıştır; envantere dokunmaz
orbis replay diff <tarama> [--json]           # eski vs yeni gözlemler: tür/konu bazında eklenen, kaybolan, değişen
orbis replay apply <tarama> <replay-id>       # isteğe bağlı: yeni gözlemlerle envanteri yeniden türet (onaylı)
```

- **Yeni gözlemler:**
  - ayrı bir **replay kimliğiyle** saklanır (`observations.replay_id`; göç gerekir);
  - eskiler silinmez;
  - envanter varsayılan olarak değişmez.
- **Karşılaştırma:**
  - gözlem anahtarı `(type, subject_key)`;
  - niteliklerde fark ayrı raporlanır;
  - sonuç `--json` ile de alınır.

**Gereken garantiler (v1.0'da taahhüt):**

1. **Ham çıktı korunur ve doğrulanır.** `Evidence.sha256` replay öncesi denetlenir; uyuşmazlık
   varsa replay reddedilir. Hata kodu yeni ve KB'de karşılığı olur.
2. **Parser sürümleri birlikte yaşar.** Bir parser'ın yeni sürümü (`@2`) geldiğinde eski sürüm
   (`@1`) en az bir küçük sürüm boyunca kayıtta kalır. Replay'in "önce/sonra" karşılaştırması buna
   dayanır; plugin parser'ları için de aynı kural `plugin_api` belgesine yazılır.
3. **`ParseContext` yeniden kurulabilir.** Tarama kaydı (`scan_id`, hedef ipucu, argv) bunun
   için yeterli; hangi alanların zorunlu olduğu yazılır.
4. **Gözlem `as_dict()` biçimi** replay diff'in girdisi olarak sabitlenir (golden testlerin
   kullandığı biçim zaten).

**Kabul kriteri:** `nmap_xml@1` için bilerek değiştirilmiş bir `@2` (test parser'ı) ile şu akış
çalışır: replay, sonra diff (beklenen ekleme ve silmeler), sonra apply. Bozuk ham dosya (özet
uyuşmazlığı) reddedilir. Lab'a hiçbir istek gitmez (ağsız test bekçisiyle).

---

## Dallar (bağımlılık sırasıyla)

```
1 stability-contract ──► 2 plugin-hardening (ADR-013, ADR-012, SDK015) ──┐
            │                                                           │
            ├──► 3 replay ──────────────────────────────────────────────┤
            ├──► 4 kb-complete ─────────────────────────────────────────┤
            ├──► 5 correlation-l3 ──────────────────────────────────────┤──► 9 closure (v1.0.0)
            ├──► 6 performance ─────────────────────────────────────────┤
            └──► 7 release-process ─────────────────────────────────────┤
8 docs (İngilizce çekirdek belgeler, stability.md, AI ADR taslağı) ─────┤
G guide-feedback (harici katkıcı geri bildirimi gelince) ───────────────┘
```

1 önce gelir: neyin dondurulduğu belli olmadan 3–6 şemaya dokunur. 3–8 birbirinden bağımsız.
G'nin zamanı geri bildirime bağlı.

### 1. `faz-7/stability-contract` — taahhüdü yaz ve testlerle koru

- **Kapsam:**
  - `docs/stability.md` (yukarıdaki tablo).
  - `tests/compat/`:
    - SDK yüzeyi ve imza anlık görüntüsü;
    - manifest, rapor ve CLI `--json` şema anlık görüntüleri (yalnızca ekleme kontrolü);
    - çıkış ve hata kodu listeleri;
    - v0.6.0'dan dondurulmuş bir workspace'in açılıp göç edilmesi.
  - Seçili komutlar için `docs/schemas/cli-*.json`.
  - Kırıcı değişiklik bekçisi: anlık görüntüyü değiştiren PR'ın CHANGELOG'da "kırıcı" işareti
    taşıması (betik + CI).
- **Kabul:** anlık görüntüden bir SDK adı silinir ya da bir rapor alanının tipi değişirse CI kırılır;
  alan eklemek geçer. v0.6.0 workspace'i v1.0 kodunda açılıyor ve rapor üretiyor.
- **Tahmin:** 1,5–2 hafta.
- **Risk:** CLI `--json` çıktılarının bir kısmı bugün tutarsız olabilir; şema öncesi
  düzeltmeler kırıcı olur. Bunlar **v1.0 öncesi** yapılmalı ve CHANGELOG'da işaretlenmeli.

### 2. `faz-7/plugin-hardening` — ADR-013, ADR-012, host'a hazır sözleşme

- **Kapsam:**
  - ADR-013: çekirdekte `CommandSpec` ve gözlem doğrulaması (argv[0], hedefler ⊆ kapsam kararı,
    yasak bayraklar, risk tabanı, env, yollar, gözlem şeması ve boyutu).
  - ADR-012: `verified.yaml`'a dosya özeti ve yüklemede karşılaştırma.
  - SDK015 (serileştirilebilirlik).
  - Manifestte isteğe bağlı `permissions:` alanı (yalnızca gösterim).
- **Kabul:**
  - Kasıtlı bozuk plugin'ler yakalanıyor: kapsam dışı hedef ekleyen, riski düşüren, `env` ile
    yol enjekte eden, dev gözlem üreten.
  - Değiştirilmiş `verified` kurulum `community` olarak ele alınıyor.
  - Mevcut 4 örnek plugin değişmeden geçiyor.
- **Tahmin:** 1,5 hafta. **Risk:** argv doğrulaması araca özgü seçenek değerlerini tam
  bilemez; yanlış pozitif → kural "hedef benzeri değer yalnızca hedef yerinde" ile sınırlı.

### 3. `faz-7/replay` — en küçük işe yarar Replay

- **Kapsam:** yukarıdaki MVP. Göç: `observations.replay_id` ve replay kayıtları tablosu.
  Parser sürümlerinin birlikte yaşaması (kayıt aynı kimliğin birden çok sürümünü tutar). TUI'de
  yalnızca görüntüleme (isteğe bağlı).
- **Kabul:** yukarıda.
- **Tahmin:** 2 hafta.
- **Risk:** eski workspace'lerde `Evidence.sha256` eksik ya da hatalı olabilir; replay bunları
  "doğrulanamadı" diye işaretler, sessizce geçmez.

### 4. `faz-7/kb-complete` — tam Knowledge Base ve çeviri

- **Kapsam:**
  - Çekirdek 6 aracın **desteklenen** parametreleri: profillerde kullanılanlar, ham argüman
    olarak izin verilen yaygın seçenekler, yasak bayrakların "neden yasak" açıklaması.
  - Spec 5.7 alanları: `when_to_use`, `performance`, `risk`, `requires_root`, `see_also`, `docs`.
  - İngilizce çeviri (KB verisi için `en` katmanı).
  - KB lint testi: şema, bağlantı ve kapsam ölçütü.
- **Kabul:** KB kapsam raporu: profillerdeki ve izin verilen ham argümanlardaki her parametre için
  tr+en girdi. `orbis plan` ya da önizlemede "açıklama yok" çıkmıyor (çekirdek araçlar).
- **Tahmin:** 2–3 hafta (içerik ağırlıklı).
- **Risk:** iş hacmi. "Tüm parametreler" (nmap'in yüzlercesi) yerine "desteklenen" tanımı
  kullanılır; bu tanım `docs/stability.md`'de yazılır.

### 5. `faz-7/correlation-l3` — Seviye 3 önerileri (8.2)

- **Kapsam:**
  - Yeni gözlem nitelikleri: TLS sertifika parmak izi, yanıt gövdesi özeti, favicon özeti (httpx
    `-hash`/TLS alanları; lab fixture'larıyla).
  - "Bu iki varlık aynı olabilir" öneri tablosu; kullanıcı kararı (kabul ya da ret) kaydedilir.
  - **Hiçbir zaman otomatik birleştirme yok.**
  - CLI `assets suggestions`, TUI listesi.
- **Kabul:** lab'da aynı uygulamayı sunan iki port/host önerilir; kabul mevcut `assets merge` ile
  birleştirir, ret kaydedilir ve öneri tekrar gösterilmez. Öneri hiçbir taramanın girdisi değil.
- **Tahmin:** 2 hafta.
- **Risk:** yanlış pozitif → yalnızca birden çok bağımsız işaret eşleşince öneri; eşik belgeli.

### 6. `faz-7/performance` — büyük workspace'ler

- **Kapsam:**
  - Sentetik büyük workspace üreteci (ör. 10 bin host, 100 bin endpoint, 1 milyon gözlem).
  - Ölçüm hedefleri: tarama sonrası türetme, `diff`, `findings list`, rapor üretimi, TUI ilk
    açılış.
  - İndeksler, sayfalama, akışlı rapor.
  - CI'da kapı olmayan, eğilim gösteren ölçüm işi.
- **Kabul:** hedefler `docs/performance.md`'de yazılı ve ölçülmüş (ör. 1 milyon gözlemde
  `findings list` < 2 s, rapor < 60 s); gerilemeyi gösteren karşılaştırma.
- **Tahmin:** 1,5–2 hafta.
- **Risk:** SQLite sınırları (R8) → yazma tek yazıcı; okuma tarafı optimize edilir.

### 7. `faz-7/release-process` — kararlı yayın süreci (18.5)

- **Kapsam:**
  - PyPI'ye **trusted publishing** ve PEP 740 attestation'ları (orbis-recon, ardından örnek
    plugin paketleri).
  - Sürüm iş akışı: etiket → derleme → test → yayın.
  - Sürüm kontrol listesi, imzalı etiket.
  - `pip install orbis-recon` belgesi; `--require-hashes` örneği.
- **Kabul:** bir RC (`1.0.0rc1`) TestPyPI'ye attestation'la yayımlanıyor; attestation
  `pypi-attestations`/`sigstore` ile doğrulanıyor; temiz makinede `pip install` ve `orbis doctor`.
- **Tahmin:** 1 hafta.
- **Risk:** PyPI adı (`orbis-recon`) ve hesap ayarı bakımcının işi (dışarıya yayın → açık onay).

### 8. `faz-7/docs` — kapsamlı dokümantasyon

- **Kapsam:**
  - İngilizce çekirdek belgeler: README, kurulum, hızlı başlangıç, CLI başvurusu,
    `stability.md`, plugin rehberinin İngilizcesi.
  - Mimari genel bakış.
  - AI modülü ADR taslağı (kod yok).
- **Kabul:** İngilizce bir okur yalnızca belgelerle kurulum, lab taraması ve plugin yazımını
  tamamlayabiliyor. Belgelerdeki komut blokları CI'da yürütülüyor (`guide-walk` deseni).
- **Tahmin:** 2 hafta.
- **Risk:** iki dilin ayrışması → komut blokları test ediliyor; metin farkı kabul edilir.

### G. `faz-7/guide-feedback` — harici katkıcı geri bildirimi

- **Kapsam:** [contributor-trial.md](../contributor-trial.md) formundan gelen her takılma
  noktası için rehber, şablon, SDK ya da hata mesajı düzeltmesi. Çekirdek gerekiyorsa ayrı bir
  çekirdek PR'ı (plugin-isolation kuralı).
- **Kabul:** her geri bildirim maddesinin karşılığı (düzeltildi ya da gerekçeli ret) bir
  tabloda. Faz 6'nın ilk bitti maddesi kanıtla "geçti"ye döner.
- **Tahmin:** geri bildirime bağlı (0,5–1 hafta).
- **Risk:** geri bildirim gelmezse madde "kısmen" kalır. v1.0 kapanışı bunu açıkça yazar,
  uydurmaz.

### 9. `faz-7/closure` — v1.0.0

16.3 bitti kontrolü (kanıtla), uyumluluk testlerinin tamamı yeşil, demo, risk kaydı, sürüm
notları, `v1.0.0` etiketi (bakımcı onayıyla). Tahmin: 0,5 hafta.

### v1.0 sonrası (v1.1+), bu fazda kod yok

- ADR-010 + ADR-011: plugin host ve Linux sandbox.
- Yerel AI modülü (`orbis-ai`, ayrı paket).
- macOS/Windows izolasyonu.
- Kurulum zamanı attestation doğrulaması (pip/uv desteğine bağlı).

## Faz 7 bitti tanımı → dallar

| Kapsam maddesi (16.3) | Dal | Not |
|---|---|---|
| Kararlı plugin API ve veri şeması taahhüdü (v1.0 kriteri) | 1, 2 | Testlerle korunur |
| Replay Mode | 3 | En küçük işe yarar sürüm |
| Tam Knowledge Base (parametreler, çeviriler) | 4 | "Desteklenen" tanımıyla |
| Korelasyon Seviye 3 önerileri | 5 | Yalnızca öneri |
| Performans (büyük workspace'ler) | 6 | Ölçülmüş hedefler |
| Kararlı sürüm ve yayın süreçleri | 7 | PyPI trusted publishing + attestation |
| Kapsamlı dokümantasyon | 8 | İngilizce çekirdek belgeler |
| İsteğe bağlı yerel AI | — | **Öneri: v1.1+** (karar) |
| (Faz 6'dan) harici katkıyla doğrulama | G | Geri bildirime bağlı |

## Test stratejisi

- **Uyumluluk:** `tests/compat/` her PR'da. Anlık görüntü değişikliği CHANGELOG "kırıcı"
  işareti ister.
- **Replay:** ağsız test bekçisiyle (`tests/netguard.py`): replay hiçbir dış bağlantı kurmaz.
- **KB:** lint + kapsam ölçütü.
- **Performans:** kapı değil, eğilim (CI artifact'ı).
- **Mevcut kapılar korunur:** ruff, mypy strict, kapsam eşikleri, entegrasyon (yalnızca lab),
  `guide-walk`, `plugin-isolation`, `dco`.

## Zaman

Spec Faz 7'yi açık uçlu bırakıyor. Bu plan: zorunlu dallar (1–8 + 9) **≈ 14–17 hafta**; G
geri bildirime bağlı. v1.1 işleri bu tahmine dahil değil.

## Faz geneli riskler

| Risk | Önlem |
|---|---|
| Kapsam büyümesi (R1): AI ve plugin host v1.0'a çekilirse | Öneri v1.1; karar kayıt altına alınır |
| Taahhüt erken verilir, sonra kırılır | Dal 1 önce gelir; v1.0 öncesi kırıcı düzeltmeler bu fazda toplanır |
| Tek geliştirici (R10) | Dallar küçük ve bağımsız; içerik ağırlıklı işler (KB, docs) katkıya açık |
| Harici doğrulama gelmez | Madde "kısmen" kalır, açıkça raporlanır |

## Bakımcıdan beklenen kararlar

1. **Yerel AI:** v1.0'ın parçası mı, v1.1+ mı? Öneri: v1.1+.
2. **ADR-013 ve ADR-012:** kabul edilip v1.0 öncesi uygulanacak mı? Öneri: evet.
3. **ADR-010 ve ADR-011:** v1.1'e mi? Öneri: evet, ama v1.0'da "host'a hazır" sözleşme
   (SDK015) ile.
4. **Kararlılık kapsamı:** `--json` çıktıları taahhüde dahil mi? Hangi komutlar? Öneri:
   yukarıdaki 7 komut.
5. **KB kapsamı:** "tüm parametreler" yerine "desteklenen parametreler" tanımı. Öneri: evet.
6. **PyPI:** `orbis-recon` adıyla yayın ve trusted publishing kurulumu (sizin hesabınız).
7. **İlk dal:** `faz-7/stability-contract`.
