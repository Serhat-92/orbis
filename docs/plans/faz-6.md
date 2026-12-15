# Faz 6 planı — Plugin ekosistemi (v0.6.0)

Durum: **kapanış** (v0.6.0 hazır; etiket bekliyor). Bitti kontrolü en altta; ilk madde
**harici doğrulama bekliyor**. Kaynak: proje tanıtımı v2.0, 16.3 Faz 6; 6.5 (Plugin Manager, güven
seviyeleri), 6.6 (Adapter sözleşmesi), 6.8 (Parser sözleşmesi), 13.2 T5 (kötü niyetli plugin)
ve T12 (tedarik zinciri), 18.4 (katkı süreci, `verified` kabul kriterleri), 18.5 (sürümleme),
Ek C (manifest şeması), ADR-008 (plugin sözleşmesi). Faz 7 (Replay, yerel AI, v1.0) için kod
yazılmaz.

## Amaç ve sınır

Topluluk katkılarına uygun, güvenli bir genişletme sistemi: **başka bir geliştirici çekirdek
koduna dokunmadan yeni bir araç adaptörü yazabilmeli**, uyumsuz bir plugin açık bir hatayla
reddedilmeli ve kullanıcı bir plugin'in **kimin kodu olduğunu ve ne yetkide çalıştığını** her
zaman görmeli.

Sınır: Python plugin'leri platformla aynı süreçte, aynı yetkiyle çalışır (spec 6.5). Bu faz
izolasyon **uygulamaz**; araştırır (dal 5). Güven seviyeleri bu fazda bilgilendirme ve
**onay kapısıdır**, sandbox değildir; belgeler bunu açıkça söyler (T5).

## Bugünkü durum (v0.5.0) ve devralınanlar

| Konu | Bugün | Bu fazda |
|---|---|---|
| Keşif | `orbis.plugins` entry point'leri her açılışta **yüklenir** (kod çalışır) | Onaylanmamış community plugin'in kodu **hiç içe aktarılmaz**; onay `orbis plugin install` ile (dal 1) |
| Güven | Manifestteki `trust` beyanı kabul ediliyor; yalnızca `core` düşürülüyor | Seviye **kaynaktan** belirlenir: yerleşik=core, doğrulanmış kayıt=verified, entry point=community, `plugin dev`=local; manifest beyanı yok sayılır (dal 1) |
| `plugin_api` | Manifest doğrulayıcısında eşitlik; genel `E2003` | Platformdan bağımsız sabit, desteklenen/kullanımdan kalkan sürümler, özel hata kodu + KB (dal 1) |
| Yükleme hataları | `Exception` yakalanıyor; çakışmada ikinci plugin reddediliyor | Her hata izole ve kodlu (`doctor`, `plugin list`); `BaseException` (ör. `SystemExit`) de platformu düşürmez; core kimliği ezilemez (dal 1) |
| CLI | yalnızca `orbis plugin list` | `list` (sağlık, `plugin_api`), `validate`, `dev`, `install` (dal 1), `test` (dal 2) |
| Risk kaydı | R7 "Kötü niyetli plugin: Faz 6"; T5, T12 | R7/T5 dal 1 ve 5'te; T12 dal 1 (bağımlılık eklenmez) ve 5 |
| v0.5.0 bilinen sınırları | Rapor/KB veri çevirisi, `report --since`, TUI'de `--raw-args` | Faz 6 ile ilgisiz; **eklenmez** (kapsam büyümesi, R1) |

## Dallar (bağımlılık sırasıyla)

```
1 plugin-api ──► 2 sdk ──► 3 template-docs ──► 4 community-adapters ──┐
                                                                     ├──► 6 closure (v0.6.0)
5 isolation-research (kod yok; 1'den sonra herhangi bir zamanda) ────┘
```

Sıra önerilenle aynı. Gerekçe: SDK, API sözleşmesi ve güven modeli sabitlenmeden yazılırsa
taban sınıflar yeniden değişir; şablon ve rehber SDK'yı öğretir; topluluk adaptörleri SDK'yı ve
rehberi gerçek bir araç üzerinde dener. Araştırma kod üretmediği için paraleldir.

### 1. `faz-6/plugin-api` — sürümleme, güven seviyeleri, sertleştirilmiş yükleyici, CLI

**Kapsam**
- `orbis/plugins/api.py`: `PLUGIN_API` (platform sürümünden bağımsız), desteklenen sürümler,
  kullanımdan kalkan sürümler (uyarı mekanizması; 18.5: kaldırmadan önce en az bir küçük
  sürüm boyunca uyarı). Eksik, geçersiz veya desteklenmeyen `plugin_api` → **E2005**
  (çözüm önerili, KB tr/en). Kontrol manifest *ayrıştırılmadan önce* yapılır, böylece sürüm
  hatası şema hatalarının arasında kaybolmaz.
- Manifest Pydantic modelinden JSON Schema: `docs/schemas/plugin-manifest-v1.json`; CI'da
  modelle senkron testi (rapor şemasıyla aynı desen).
- Yükleyici: her plugin hatası izole (**E2007**: yüklenemedi, sözleşme ihlali); `BaseException`
  alt sınıfları (`SystemExit` …) dahil, `KeyboardInterrupt` hariç. Aynı kimlik iki kez →
  **E2006** çakışma, iki kaynak da adlandırılır; `core` kimliği hiçbir harici plugin'e verilmez.
- Güven seviyesi kaynaktan:
  - `core`: platform paketi.
  - `verified`: paketle gelen salt okunur bir kayıt (dağıtım adı + sürüm); şimdilik **yalnızca
    meta veri**, imza dal 5'in araştırma konusu. Kayıt bu fazda boş başlar.
  - `community`: diğer entry point'ler. **Onay verilmeden kodu içe aktarılmaz**; `plugin list`
    ve `doctor` onu "onay bekliyor" olarak gösterir. `orbis plugin install <dağıtım>` açık
    uyarıyı ("platformla aynı yetkide çalışan üçüncü taraf kod") gösterir ve onayı dağıtım adı +
    sürümüyle kaydeder; sürüm değişirse onay yeniden istenir.
  - `local`: yalnızca `orbis plugin dev <dizin>` ile; her yüklemede uyarı.
  - Manifestin `trust:` beyanı harici plugin'de yok sayılır ve uyarı verilir (taklit edilemez).
- Manifest doğrulaması: `tool.executable` yalnızca ad (yol, `..`, `-` ile başlayan ad yok),
  profillerde girdi/çıktı dosyası bayrakları yasak, `extra="forbid"` korunur.
- CLI: `orbis plugin list` (id, sürüm, kaynak, güven, sağlık, `plugin_api`, durum),
  `orbis plugin validate <dizin|manifest>`, `orbis plugin dev <dizin>` (ve kapatma),
  `orbis plugin install <dağıtım>` (yalnızca pip/uv ile **zaten kurulu** paketi keşfeder ve onay
  ister; indirme yok).

**Kabul kriterleri**
- **Faz 6 DoD 2:** uyumsuz `plugin_api` E2005 ve çözüm önerisiyle reddediliyor; platform
  çalışmaya devam ediyor.
- Testler: sürüm uyumsuzluğu/eksik/geçersiz, kullanımdan kalkma uyarısı, bozuk manifest, çakışan
  kimlik, core ezme denemesi, hatalı plugin'in (import hatası, `SystemExit`, sözleşme ihlali)
  diğerlerini etkilememesi, güven seviyesi taklidi, onaysız community kodunun içe aktarılmaması.
- Gerçek bir harici paketi taklit eden test paketi: `*.dist-info` + `entry_points.txt` ile
  `importlib.metadata` üzerinden keşif → onay → kullanım (uçtan uca).
- Hypothesis: rastgele bozuk manifestler yükleyiciyi çökertmez, doğrulama hatası döner.
- **T5/T12:** keşif ve yükleme sırasında hiçbir dış süreç başlamaz ve hiçbir ağ bağlantısı
  açılmaz (testte `subprocess`/`asyncio` süreç oluşturma ve `socket.connect` engellenir).
- Dışarıdan görünen değişiklikler (yeni hata kodları, onaysız community plugin'in artık
  yüklenmemesi) PR'da ve CHANGELOG'da **breaking** olarak işaretlenir.

**Tahmin:** 1,5 hafta. **Riskler:** onay kapısı mevcut kullanıcıların kurulu plugin'lerini
"onay bekliyor"a düşürür → kırıcı değişiklik olarak duyurulur, `plugin install` tek komut.

### 2. `faz-6/sdk` — `orbis.sdk` ve plugin test standardı

**Kapsam**
- `orbis.sdk`: kararlı, belgelenmiş yüzey (taban `Adapter`/`Parser`, `CommandSpec`,
  `Observation` kurucular, hedef doğrulama ve argv yardımcıları, coverage yardımcıları). Çekirdek
  iç modülleri (`orbis.core`, `orbis.storage` …) SDK'nın parçası değildir; mimari test plugin
  şablonunun yalnızca `orbis.sdk` içe aktardığını denetler.
- Test standardı: `orbis plugin test <dizin>` ve pytest eklentisi (`pytest -p orbis.sdk.pytest_plugin`)
  aynı sözleşme testlerini çalıştırır:
  - `build()` saf mı (aynı istek → aynı argv; dosya/ağ/süreç yok),
  - kullanıcı değerleri `-` ile başlayamıyor ve hedefler `--` sonrasında mı (T1),
  - shell yok (argv listesi; `shell=True`, `sh -c` yok),
  - profillerde yasak bayrak yok, `forbidden_raw_flags` beyan edilmiş mi,
  - **fixture + golden zorunlu** (araç sürümü başına; 18.4 `verified` için en az iki sürüm),
  - coverage beyanı var mı, kullanılan her parametre için KB girdisi var mı.
- SDK sürümü `plugin_api` ile bağlanır; SDK'daki kırıcı değişiklik yeni `plugin_api` demektir.

**Kabul kriterleri:** yerleşik adaptörlerden biri (ör. WhatWeb) SDK üzerinden yeniden ifade
edilebiliyor ve sözleşme testlerini geçiyor; her sözleşme kuralı için kasıtlı bozuk bir örnek
plugin testte yakalanıyor.

**Tahmin:** 2 hafta. **Riskler:** SDK yüzeyini fazla geniş açmak → yalnızca dal 4'ün gerçekten
kullandığı yüzey; geri kalanı iç kalır.

### 3. `faz-6/template-docs` — şablon, rehber, `verified` kriterleri

**Kapsam**
- `templates/plugin/` (ayrı depo olarak kopyalanabilir): `pyproject.toml` (entry point),
  manifest, minimal adaptör + parser, fixture + golden, KB girdileri, CI iş akışı (sözleşme
  testleri, `pip-audit`). Kopyalanıp adı değiştirildiğinde testleri geçer.
- `docs/plugin-guide/`: başla, manifest, adaptör, parser, coverage, KB, test, yayın, güven
  seviyeleri ve T5 ("community plugin = tam yetkili kod").
- `verified` kabul kriterleri (18.4) kontrol listesi ve başvuru akışı; `CONTRIBUTING.md`'ye
  plugin bölümü, PR şablonuna güvenlik soruları.

**Kabul kriteri — "çekirdeğe dokunmadan yeni adaptör" nasıl doğrulanır:**
1. **Otomatik rehber yürüyüşü (CI):** temiz bir sanal ortamda yalnızca yayımlanmış orbis wheel'i
   kurulur; rehberdeki komut blokları sırayla çalıştırılır (şablonu kopyala → adı değiştir →
   manifest/adaptör/parser'ı doldur → `orbis plugin test` → `pip install` → `orbis plugin
   install` → sahte araçla uçtan uca tarama). Rehber değişip adımlar bozulursa CI kırılır.
   Orbis kaynak ağacı bu ortamda **yoktur**; çekirdek değişikliği teknik olarak imkânsızdır.
2. **Dal 4 dogfooding:** topluluk adaptörlerinin PR'ı `src/orbis/` altında hiçbir dosyaya
   dokunmaz (CI'da yol denetimi).
3. **Gerçek harici katkı (spec: "en az bir harici katkıyla doğrulanmış"):** projeye yabancı bir
   geliştiricinin yalnızca rehberle bir adaptör yazması. Bu bir insan gerektirir; kapanışta
   yapılmadıysa DoD maddesi **"kısmen"** olarak raporlanır, uydurulmaz.

**Tahmin:** 1,5 hafta.

### 4. `faz-6/community-adapters` — Subfinder ve Nuclei (ayrı paketler)

**Kapsam**
- Depoda ama çekirdek paketin dışında: `plugins/orbis-subfinder/`, `plugins/orbis-nuclei/`
  (ayrı `pyproject.toml`, ayrı sürüm, yalnızca `orbis.sdk`).
- Subfinder: JSONL, **PASİF** (`contacts_target: false`; yalnızca pasif kaynaklara sorar), çıktı
  adlar kapsam **adayı** olur (spec 10.5), asla otomatik tarama girdisi olmaz.
- Nuclei: JSONL; şablon etiketlerine göre risk: varsayılan profil yalnızca bilgi toplama
  şablonları (AKTİF), müdahaleci şablon etiketleri (`intrusive`, `dos`, `fuzz` …) **MÜDAHALECİ**
  risk düzeyi ve güçlü onay; şablon güncelleme (`-update-templates`) ve dış istek yapan bayraklar
  yasak.
- Lab'a Nuclei için hedef şablon/servis; gerçek çıktılarla fixture + golden (iki sürüm hedefi).

**Kabul kriterleri:** iki paket de `orbis plugin test`'i geçer, onaydan sonra keşfedilir, lab'a
karşı çalışır; PR çekirdek kaynağa dokunmaz. Bu dal ağ erişimi gerektiren araç kurulumunu
içerir: kurulum komutları kullanıcıya verilir, otomatik indirme yapılmaz.

**Tahmin:** 2 hafta. **Riskler:** Subfinder'ın pasif kaynakları internete çıkar → lab testi
yalnızca yerel yapılandırılmış/sahte kaynakla; gerçek internet sorgusu yapılmaz. Nuclei şablon
deposu ağdan iner → testler paketlenmiş yerel şablonlarla.

### 5. `faz-6/isolation-research` — izolasyon ve imzalama (rapor; **kod yok**)

`docs/research/plugin-isolation.md`:
- Alt süreçte çalıştırma (adaptör `build`/parser'ın ayrı süreçte, JSON-RPC benzeri sınırla),
  maliyet ve sözleşmeye etkisi.
- İzin modeli (dosya sistemi, ağ, süreç; manifestte beyan; Linux'ta seccomp/landlock/namespace
  seçenekleri, macOS/Windows sınırları).
- İmza ve sürüm sabitleme: sigstore/PEP 740 kanıtları, `verified` kaydının imzalanması, hash
  sabitleme; T12 (tedarik zinciri) ile ilişkisi.
- T5 ve T12 için artık risk; Faz 7 veya sonrasına öneri (karar ADR olarak).

**Kabul kriteri:** seçenekler karşılaştırmalı, ölçüm veya kaynakla desteklenmiş; önerilen yol ve
reddedilenlerin gerekçesi; açık sorular. **Tahmin:** 1 hafta.

### 6. `faz-6/closure` — kapanış ve v0.6.0

16.3 bitti kontrolü (kanıtla), uçtan uca demo (plugin kur → onayla → lab'a karşı tara → rapor),
risk kaydı (R7, T5, T12), README/CHANGELOG/roadmap, sürüm PR'ı, `v0.6.0` etiketi.
**Tahmin:** 0,5 hafta.

## Faz 6 bitti tanımı → dallar

| Bitti tanımı (16.3) | Dal | Kanıt (planlanan) |
|---|---|---|
| Başka bir geliştirici çekirdek kaynak kodunu değiştirmeden yeni bir araç adaptörü geliştirebiliyor (en az bir harici katkıyla doğrulanmış) | 2, 3, 4 (+6) | Temiz sanal ortamda rehber yürüyüşü (CI); topluluk adaptörlerinin PR'ı çekirdeğe dokunmuyor (yol denetimi); **gerçek harici katkı** — insan gerektirir, yapılmadıysa "kısmen" raporlanır |
| Uyumsuz `plugin_api` sürümüne sahip bir plugin açık bir hata mesajıyla reddediliyor | 1 | E2005 + KB; uyumsuz/eksik/geçersiz sürüm testleri; uçtan uca test paketi |

Spec kapsam maddeleri: SDK (2), şablon deposu ve rehber (3), test standardı (2), `plugin_api`
sürümleme (1), güven seviyeleri (1), örnek topluluk adaptörleri (4), izolasyon/imzalama
araştırması (5).

## Test stratejisi

| Katman | Yöntem |
|---|---|
| Yükleyici | Sahte entry point'ler + gerçek `importlib.metadata` keşfi (geçici `*.dist-info`); hata türleri tek tek |
| Manifest | Pydantic doğrulama, JSON Schema senkron testi, Hypothesis ile bozuk girdiler |
| Güven | Kaynak → seviye tablosu; taklit denemeleri; onay kaydı ve sürüm değişince yeniden onay |
| T5/T12 | Keşif/yüklemede süreç ve ağ çağrısı engellenir, ihlal testi başarısız eder |
| SDK sözleşmesi | Her kural için kasıtlı bozuk örnek plugin |
| Rehber | Temiz sanal ortamda komut bloklarının çalıştırılması (CI) |
| Topluluk adaptörleri | Gerçek araç çıktılarıyla fixture + golden; lab (yalnızca yerel hedefler) |

## Zaman

| Dal | Tahmin |
|---|---|
| 1 plugin-api | 1,5 hf |
| 2 sdk | 2 hf |
| 3 template-docs | 1,5 hf |
| 4 community-adapters | 2 hf |
| 5 isolation-research | 1 hf (paralel) |
| 6 closure | 0,5 hf |
| **Toplam** | **~7,5 hafta** (5 paralel yürürse ~6,5) |

## Faz geneli riskler

| Risk | Önlem |
|---|---|
| R7/T5 Kötü niyetli plugin | Onaysız community kodu içe aktarılmaz; seviye kaynaktan; açık uyarı; belgeler "tam yetkili kod" der; izolasyon araştırması |
| T12 Tedarik zinciri | Faz 6 yeni çalışma zamanı bağımlılığı eklemez; şablonda `pip-audit`; imza araştırması |
| Kırıcı değişiklik (onay kapısı, hata kodları) | CHANGELOG ve PR'da "breaking"; `plugin install` tek adım |
| Harici katkı DoD'si insan ister | Otomatik rehber yürüyüşü + dogfooding; kapanışta dürüst durum |
| R1 Kapsam büyümesi | v0.5.0 bilinen sınırları ve Faz 7 maddeleri eklenmez |

## İlk dal

`faz-6/plugin-api`, bu planın PR'ı açıldıktan sonra `main`'den açılır.

## Faz 6 bitti kontrolü (v0.6.0, kanıtla)

Kanıtların çoğu test adı (birim testler CI'da her PR'da; entegrasyon testleri yalnızca lab'a
karşı) veya komut çıktısıdır. CI çalıştırması: [#33](https://github.com/Serhat-92/orbis/pull/33)
(`test`, `integration`, `guide-walk`, `plugin-isolation` hepsi yeşil); uçtan uca kayıt:
[demo.md, v0.6.0](../demo.md#v060-plugin-ekosistemi-rehber--kendi-pluginin--topluluk-adaptörü--lab).

| Bitti tanımı / kapsam maddesi | Sonuç | Kanıt |
|---|---|---|
| Başka bir geliştirici **çekirdek kaynak kodunu değiştirmeden** yeni bir araç adaptörü geliştirebiliyor | ✔ teknik olarak | CI `guide-walk`: temiz venv + yalnızca wheel, rehber komutları sırayla; orbis'in kurulu wheel'den geldiği denetleniyor (`scripts/guide_walk.py`). CI `plugin-isolation`: plugin PR'ı `src/orbis/`'e dokunamaz (`scripts/check_plugin_isolation.py`, `test_isolation_check`); #32 bu işi geçti. Demo P1 |
| …**en az bir harici katkıyla doğrulanmış** | ◐ **harici doğrulama bekliyor** | Henüz yapılmadı. Görev ve geri bildirim formu: [contributor-trial.md](../contributor-trial.md). Topluluk adaptörlerinde çekirdek eki gerekti ve ayrı bir PR oldu (#30); bu, harici bir yazarın da karşılaşabileceği bir sınırdır |
| Uyumsuz `plugin_api` sürümüne sahip bir plugin açık bir hata mesajıyla reddediliyor | ✔ | `test_invalid_or_missing_plugin_api`, `test_unsupported_plugin_api_explains_direction`, `test_broken_plugin_is_isolated_and_coded` (E2005 durumu), `test_cli_validate_and_dev` (`--json` çıktısında `E2005`), `test_nmap_adapter.py::test_manifest_validation`; demo P2 (`E2005 … uyumsuz plugin_api '9'; bu platform 1 destekliyor`, çıkış 1) |
| Plugin SDK | ✔ | `orbis.sdk` (`BaseAdapter`, `BaseParser`, gözlem kurucuları, `hostname_observation`, `finding_observation`); `tests/unit/test_sdk.py` (37 test: örnek WhatWeb plugin'i 14 kuralı geçer, her kural için bozuk varyant yakalanır) |
| Şablon deposu | ✔ | `templates/plugin/` (`rename.py`, sahte araç, iki araç sürümünden fixture + golden, CI iş akışı); `tests/unit/test_plugin_template.py` (32 test: adlandırılmış kopya `--verified` geçer) |
| Geliştirme rehberi | ✔ | [docs/plugin-guide/](../plugin-guide/README.md) 10 bölüm (bağlantılar testte doğrulanıyor); `CONTRIBUTING.md` plugin bölümü; PR şablonunda güvenlik kontrol listesi |
| Test standardı (fixture + golden zorunluluğu) | ✔ | `orbis plugin test` / `pytest -p orbis.sdk.pytest_plugin`: SDK001–SDK014; `--verified` uyarıları başarısızlık sayar (iki araç sürümü); `verified` kabul kriterleri ve başvuru akışı [10-verified.md](../plugin-guide/10-verified.md) |
| `plugin_api` sürümleme ve uyumluluk kontrolü | ✔ | `test_plugin_api_is_independent_of_platform_version`, `test_deprecated_plugin_api_warns`; ADR-009 |
| Güven seviyeleri | ✔ | `test_unacknowledged_plugin_code_is_never_imported`, `test_acknowledged_community_plugin_loads_with_warning`, `test_manifest_cannot_declare_its_own_trust`, `test_verified_comes_from_registry_and_still_needs_acknowledgement`, `test_new_package_version_requires_acknowledgement_again`, `test_broken_plugin_is_isolated_and_coded` (E2006: çekirdek kimliği `whatweb` ezilemez), `test_local_plugin_only_via_dev_mode`; demo P1/P3 (onay bekliyor → community uyarısı) |
| Örnek topluluk adaptörleri (Nuclei, Subfinder) | ✔ | `plugins/orbis-nuclei`, `plugins/orbis-subfinder` (ayrı `pyproject.toml`, yalnızca `orbis.sdk`); `tests/unit/test_community_plugins.py` (95 test: sözleşme, onay sonrası keşif, risk, zorunlu bayraklar); `tests/integration/test_lab_plugins.py` (gerçek nuclei 3.11.1, lab); `tests/integration/test_offline_guard.py` (ağsız çalışma, dış bağlantı denemesi testi kırar); demo P3. Sınır: Subfinder fixture'ları sentetik (gerçek çıktı internet gerektirir); ikisi de tek araç sürümü (`verified` değil) |
| Plugin izolasyonu ve imzalama araştırma raporu | ✔ | [research/plugin-isolation.md](../research/plugin-isolation.md) + 4 deneme (`docs/research/spikes/`); ADR-010…013 taslakları (durum: **Önerildi**, karar bakımcıda) |

**Sonuç:** Faz 6'nın kapsam maddelerinin hepsi teslim edildi; bitti tanımının ikinci maddesi
karşılandı; ilk madde **teknik olarak** karşılandı ama spec'in istediği **harici katkı** henüz
yok, bu yüzden "kısmen / harici doğrulama bekliyor".

