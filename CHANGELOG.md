# Changelog

Biçim [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/), sürümleme [SemVer](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-27

orbis 1.0.0 is the first stable release of orbis, a reconnaissance and orchestration CLI for
security tools that is scope-checked, previewed and evidence-linked. Use it only on systems you
own or are authorized to test.

### Install

```bash
pip install orbis-recon
```

orbis does not bundle the external tools (Nmap, FFUF, WhatWeb, httpx, Gobuster, DNSx); see the
[installation guide](docs/en/install.md). Every release file on PyPI has a PEP 740 attestation from
`Serhat-92/orbis` (`release.yml`); see [releasing](docs/en/releasing.md) for how to verify it.

### The stability promise starts here

From 1.0.0 on, for all of 1.x, these do not break: the `orbis.sdk` surface and `plugin_api`
"1", the plugin manifest schema, the workspace schema (with automatic migration), CLI exit
codes, `E####` error codes, the `--json` output of 8 commands and the JSON report schema.
Details and the tests that guard them: [stability promise](docs/en/stability.md).

### What is new since 0.6.0

- **Replay:** parse stored raw output again, with a newer parser, without touching the target.
- **Full knowledge base:** every supported parameter of the six core tools explained in English
  and Turkish, checked against each tool's own help; forbidden flags explain why.
- **Correlation level 3:** "these two assets may be the same" suggestions (certificate, body
  and favicon hashes); never merged automatically.
- **Large workspaces:** incremental derivation, streaming reports, paging in the TUI; measured
  targets in [performance.md](docs/performance.md) (in Turkish).
- **English documentation:** README, installation, quickstart, CLI reference, stability
  promise, plugin guide, architecture overview, and more.
- **Release process:** release tags signed by the maintainer, trusted publishing (no API
  token), PEP 740 attestations, and checks after publishing. CI does not verify the tag
  signature.
- **Hardening:** the core validates every command a plugin builds (ADR-013); more raw flags of
  httpx, dnsx, ffuf, gobuster and whatweb are forbidden because they read files, write files or
  reach hosts outside the scope.
- **Security fixes from the pre-release audit (1.0.0rc3):**
  - A forbidden raw flag can no longer be written differently to get past the check: with one
    or two dashes (`-proxy` / `--proxy`) for ffuf, httpx, dnsx and gobuster, or as a single-dash
    long option or a unique prefix (`-datadir`, `--datad`) for nmap and whatweb, which accept
    those spellings.
  - nmap: `--proxies` and `--dns-servers` are forbidden as raw arguments.
  - A name that resolves to an explicitly **excluded** IP is refused for every test type. Before,
    `orbis scope check` allowed it for `active-web` and `intrusive` with only a warning; the
    core web tools were still refused because they pin the resolved IP.
- **English interface (1.0.0rc4):** labels, units, plurals, suggestion reasons and the titles
  of rule findings that stayed in Turkish are translated. `--json` output and reports are
  unchanged.
- **TUI:** a late tab-activation event no longer moves the keyboard focus away from the field
  you chose in the same tab, and no longer takes you back to the tab you just left (1.0.0rc6).
- **Fixes from an internal trial (1.0.0rc6):**
  - An empty option value is refused instead of being treated as "not given". Before,
    `--ports ""` scanned the profile's ports, and `scope add --tests ""` allowed every test
    type, including intrusive ones.
  - Workflow approval keys follow the interface language (`y`/`a`/`n`/`l` in English); an
    invalid answer asks again instead of counting as "no".
  - `orbis --json history` always gives a risk level from the schema, also for refused scans.
  - The preview of a refused target says that it is out of scope and why.

### Breaking changes since 0.6.0 (KIRICI)

- **Workspace schema 7 → 10** (replay, correlation suggestions, indexes). Old workspaces are
  migrated automatically, with a backup first. Downgrading is not supported.
- **`--json` fixes made before the promise froze them:**
  - `orbis --json scope check` now prints JSON (it used to print text).
  - Timestamps in `--json` output are ISO 8601 with explicit UTC (`2026-12-16T11:57:49.707413Z`).
  - Timestamps in the JSON report are explicit UTC.
  - `workflow status` (list) gives `workflow` as `id@version`, like the single view.
  - A missing `reason` is `null`, not `""`.
- **Default report name (1.0.0rc6):** without `--name`, `orbis report generate` writes
  `reports/report-<UTC time>.<format>` (it was `rapor-<time>`). Existing reports keep their name.
- **nmap: no NSE in raw arguments.** `--script` and its relatives, `-sC` and `-A` are refused as
  raw arguments, because NSE scripts can connect to hosts that did not pass the scope decision
  and can add new targets. Before, `--script` ran as an intrusive scan with typed strong
  approval. The `deep` profile now runs `--script "default and not (external or broadcast)"`
  instead of `-sC`: the default scripts without `http-open-proxy` and `socks-open-proxy`, which
  make requests to an outside site through the target. Its risk level and approval are
  unchanged.

### Outside contributor check

The Phase 6 criterion "another developer can build an adapter
without changing the core, confirmed by an outside contribution" is **not met yet**. CI walks
the plugin guide end to end on every change and two community adapters (Nuclei, Subfinder) are
built only on `orbis.sdk`, which shows it is technically possible; an outside confirmation is
still missing. No outside feedback had arrived when 1.0.0 was prepared (2026-12-27); the maintainer
decided to ship before the end of the planned window (2027-01-03). An internal trial done with
an AI assistant led to the 1.0.0rc6 fixes, but it does not count as an outside confirmation. The
trial stays open: [contributor-trial.md](docs/en/contributor-trial.md).

### Known limits

- **Plugins are full code:** approving a plugin runs its code with orbis's rights. `verified`
  is a review mark, not a sandbox. A plugin host and a Linux sandbox are planned for 1.1
  (ADR-010, ADR-011).
- **Scope bypass through a malicious plugin** is only partly reduced: the core re-validates
  every command, but in-process code could change the validation too.
- A plugin's **dependency tree** is not covered by approval or by `verified`.
- Some tools make **their own network probes** that cannot be turned off; these are
  documented.
- Each core tool has real lab fixtures for **one** version only.
- Reports and some `orbis diff` texts are in Turkish only.
- In the English interface, some workflow table headings and state texts are still in Turkish.
- Only Linux is tested.
- The optional local AI module is not part of 1.0 (decision of 2026-12-16; ADR-014 draft).
- Some TUI tests have failed rarely in CI (R16). Two causes were product bugs and are fixed; at
  least one rare failure is still unexplained.
- The `deep` profile's NSE selection relies on the `script.db` of the nmap you installed: a
  script added by hand or tagged with the wrong category is not caught. The selection was
  checked on nmap 7.90 (the oldest supported) and 7.993.
- The core has no intrusive raw-argument path any more (NSE was the only one); intrusive scans
  come only from plugins that declare them (for example nuclei).

Full list of changes: the `1.0.0rc1`–`1.0.0rc6` sections below.

### Türkçe özet

orbis 1.0.0 ilk kararlı sürümdür; kararlılık taahhüdü bu sürümle başlar
([stability.md](docs/stability.md)). Kurulum: `pip install orbis-recon`. 0.6.0'dan bu yana yenilikler:
replay, tam KB (Türkçe ve İngilizce), korelasyon Seviye 3 önerileri, büyük workspace'ler,
İngilizce belgeler, imzalı ve attestation'lı yayın süreci, plugin komutlarının çekirdekte
yeniden doğrulanması. Kırıcı değişiklikler: workspace şeması 7 → 10 (otomatik göç, geri göç yok)
ve taahhütten önce yapılan `--json` düzeltmeleri; nmap'te ham argümanda NSE yasağı (`deep`
profili sabit bir betik seçimiyle çalışır). Sürüm öncesi denetimin güvenlik düzeltmeleri (rc3):
yasak bayrağın tire sayısı ya da önekle aşılamaması, nmap `--proxies`/`--dns-servers` yasağı,
dışlanmış IP'ye çözülen adın her test türünde reddi. rc4: İngilizce arayüz düzeltmeleri.
rc6 (iç deneme): boş seçenek değerinin reddi, arayüz dilinde onay tuşları, `history`'de her zaman
geçerli risk, reddedilen hedefin açıklaması, TUI'de sekmenin kendiliğinden geri dönmemesi;
varsayılan rapor adı artık `report-<UTC zaman>`.
Harici katkıcı doğrulaması **karşılanmadı**: geri bildirim gelmedi ve sürüm, planlanan süre
(2027-01-03) dolmadan bakımcının kararıyla çıktı; yapay zekâ ile yapılan iç deneme bunun yerine
geçmez, [deneme](docs/contributor-trial.md) açık kalır. Bilinen sınırlar yukarıdaki listede.

### Docs (belgeler: harici deneme sayfası rc6 ile)
- `docs/contributor-trial.md` (tr+en) `1.0.0rc6`'yı kurdurur ve aynı etiketi klonlatır; adımlar
  PyPI'deki paketle yeniden yürütüldü. Docker lab adımı rc6 ile yeniden başlatılmadı (sayfada
  yazıyor; `lab/` rc4'ten beri değişmedi).

## [1.0.0rc6] - 2026-12-26

### Changed (rapor: varsayılan ad `report-<zaman>` (B-10))
- **Davranış değişikliği:** `orbis report generate` `--name` verilmeden çalışınca rapor artık
  `reports/report-<UTC zaman>.<biçim>` olarak yazılır (önceden `rapor-<zaman>`); arayüz
  dilinden bağımsız. Önceki adlara bakan betikler güncellenmeli. Eski raporların adı
  değişmez. `--name` yardımı, `docs/reports.md` ve CLI başvurusu (tr+en) güncellendi.

### Fixed (workflow: onay tuşları arayüz dilinde (B-01))
- İngilizce arayüzde workflow onay istemi "e=yes, t=…, h=no" gösteriyordu ve `y` sessizce
  "hayır" sayılıyordu. Tuşlar artık arayüz dilini izler: İngilizcede `y`/`a`/`n`/`l`, Türkçede
  `e`/`t`/`h`/`s`. Geçersiz bir yanıtta (öteki dilin tuşu dahil) istem yeniden sorulur;
  Enter önceki gibi "hayır"dır. `docs/workflows.md` ve hızlı başlangıç (tr+en) güncellendi.

### Fixed (CLI: boş seçenek değeri reddedilir (B-05))
- `--ports ""` yok sayılıyor ve profilin portları (ör. `--top-ports 1000`) taranıyordu. Artık
  E1001 ile reddedilir (`--ports cannot be empty.`); yalnızca boşluk da aynı.
- Aynı kalıp (boş değer = verilmemiş) şu seçeneklerde de vardı, hepsi reddedilir:
  - `scan … --raw-args ""` (E1000) ve `--timeout 0` (E1000; önceden profilin süresi kullanılıyordu);
  - `scope add` / `scope candidates accept --tests ""` (veya `","`): önceden **tüm test türlerini,
    müdahaleci dahil,** veriyordu; artık kullanım hatası (çıkış 2), kural eklenmez;
  - `report generate --name ""` (E1008; önceden varsayılan ad), `replay run --parser ""`
    (E5002; önceden taramanın parser'ı) ve `assets suggestions accept --canonical ""` (E1014;
    önceden öneride A).
- Değişmeyenler: TUI formlarında boş alan "varsayılan" anlamını korur; `--note ""` not
  yazmamakla aynıdır.

### Fixed (test: bulgu ayrıntısı)
- `test_findings_selection_loads_history` seçimi gerçekten denetler: `F-0002` ve
  `false_positive` bulgu tablosunda zaten göründüğü için ekran metnine dayalı bekleme seçimden
  önce geçiyordu; CI'da ardından alınan ekran görüntüsü tablo yeniden doldurulurken boş çıktı.
  Test artık ayrıntı alanını bekler ve denetler (seçim yapılmazsa açık iletiyle başarısız olur).
  Yalnızca test; ürün kodu değişmedi.

### Fixed (history: risk her zaman şemaya uyar (B-03))
- Komutu kurulamadan reddedilen tarama (bilinmeyen profil, yasak ham argüman) `risk` alanını
  boş (`""`) yazıyordu; `orbis --json history` çıktısı `cli-history` şemasındaki enum'a
  uymuyordu. Şema değişmedi; artık gerçek risk yazılır: profilin riski, ham argümanların
  manifestteki yükseltmeleriyle (ör. `standard` + `-A` → `active`); bilinmeyen profilde aracın
  manifest riski.
- Eski workspace'lerde kayıtlı `""` değerleri `--json` çıktısında saklanan araç ve profilden
  hesaplanır (veritabanı değişmez); araç artık kurulu değilse "bilinmiyor" anlamında
  `intrusive`. `docs/stability.md` (tr+en) bunu bir cümleyle yazar.
- Yeni test (`tests/unit/test_cli_json_states.py`): tamamlanan, zaman aşımına uğrayan,
  reddedilen, vazgeçilen ve içe aktarılan taramalar, onay bekleyen workflow görevleri ve eski
  `""` kayıtlarıyla her tarama durumu; 8 `--json` komutunun hepsi şemaya göre doğrulanır.

### Fixed (önizleme: hedef açıklaması kapsam kararını söyler (B-06))
- Kapsamca reddedilen hedefin parametre açıklaması da "Hedef (kapsam kontrolünden geçti)"
  diyordu: metni adaptör, kapsam kararından habersiz yazıyordu. Artık çekirdek metni bu
  önizlemenin kararına bağlar: izinli hedefte önceki metin, reddedilende
  `Hedef (kapsam dışı: <neden>; çalıştırılmaz)` / `Target (out of scope: <reason>; will not run)`.
  CLI, TUI ve `--json` önizlemesinin `explanations` alanı aynı metni gösterir.
- Yerleşik adaptörlerin kendi metni yansız `Hedef`; plugin adaptörlerinin hedef açıklamaları
  da çekirdekçe karara bağlanır (`orbis.sdk` değişmedi).

### Fixed (TUI: sekme kendiliğinden geri dönmez (R16))
- Bir sekmeye geçince arayüz nadiren önceki sekmeye (ör. Dashboard) geri dönüyordu; ardından
  basılan tuşlar yanlış ekrana gidiyordu. Neden: Textual sekme etkinleşme ve odak iletilerini
  geç gönderebiliyor; bırakılan sekmenin geç iletisi odağı oraya veriyor, Textual da odağı
  izleyip sekmeyi değiştiriyordu. Artık etkin olmayan sekmenin iletisi işlenmez, gizli
  sekmeye odak verilmez ve sekmeyi yalnızca kullanıcı değiştirir. CI'da ara sıra görülen
  `test_scan_detail_command_is_masked` zaman aşımının nedeni buydu.

### Docs (belgeler: iç deneme geri bildirimi (tr+en))
- Hızlı başlangıç: TUI satırı formun `ctrl+s` ile gönderildiğini yazar (`Scans: n → ctrl+s →
  önizleme → y`, `Reports: n → ctrl+s`) (B-11); lab'ın bütün dinleyicileri tabloda
  (`127.0.0.1:{18080,12222,18443,15353}`, `127.0.0.2:{18443,18444}`) ve sayfanın yalnızca
  ilk ikisini taradığı (K-05).
- Plugin rehberi: `self.jsonl()` ve `self.json()` imzaları, döndürdükleri ve bozuk girdide
  davranışları (uyarı + `PARTIAL` / `ValueError`), örnekle (E-02); `consumes`, `produces`,
  `capabilities` ve `coverage.check` için v1.0'da bilinen değerler ve çekirdeğin onlarla ne
  yaptığı (E-01; şemaya enum eklenmedi).
- Plugin şablonu: `pyproject.toml` yorumu SDK001–SDK015 (E-07).
- Yol haritası: 1.0'a alınmayan iç deneme bulguları v1.1 adayı.

## [1.0.0rc5] - 2026-12-23

### Fixed (TUI: odak)
- Sekme açılınca odağı ana tabloya veren `focus_main`, odak zaten aynı sekmedeki bir alandaysa
  artık dokunmaz. Textual sekme etkinleşme iletisini geç ve birden çok yerden gönderebiliyor; geç
  gelen ileti, kullanıcının seçtiği alandan (ör. Kapsam ekranındaki kontrol kutusu) odağı tabloya
  geri alıyor, ardından yazılan tuşlar tabloya gidiyordu. CI'da ara sıra görülen
  `test_scope_check_from_screen` zaman aşımının (R16) nedeni buydu.

### Docs (v1.0 kapanış belgeleri)
- Faz 7 kapanış tablosu: Demo ✔ (#108); yayın satırı güncel sürüm 1.0.0rc4.
- `docs/risks.md` R16: `test_scope_check_from_screen`'in nedeni bulundu ve düzeltildi (#116);
  diğer üç örnek için neden kanıtlanamadı, hâlâ açık.
- Sürüm notu taslağı: rc3 güvenlik düzeltmeleri (yasak bayrak yazımları, nmap `--proxies` /
  `--dns-servers`, dışlanmış IP'ye çözülen ad), rc4 İngilizce arayüz ve TUI odak düzeltmesi
  eklendi; iki varyant duruyor.
- Katılımcı denemesi (tr+en): sayfa PyPI'deki 1.0.0rc4 ile Docker lab dahil baştan sona
  denetlendi; git etiket uyarısı ve yayın sonrası PyPI gecikmesi notu.

## [1.0.0rc4] - 2026-12-22

### Added (nmap: deep profili lab kaydı)
- `tests/fixtures/nmap/7.993/lab_deep.xml`: deep profilinin (`--script "default and not
  (external or broadcast)"`) lab'daki gerçek nmap 7.993 çıktısı ve golden'ı; `scripts/
  capture_fixtures.py` bunu da yakalar. İlk gerçek NSE betik çıktısı fixture'ı (önceki betik
  fixture'ları sentetikti). Yönlendirme deneyi: NSE betikleri 127.0.0.1'den 127.0.0.2'ye
  yönlendirmeyi izlemedi (127.0.0.2'ye 0 bağlantı).

### Fixed (İngilizce arayüz)
- İngilizce arayüzde Türkçe kalan metinler çevrildi (1.0 lab demosunda görüldü): komut
  önizlemesinde `Parametre` başlığı, `sn` birimi (`900 s`) ve `Scans` etiketi (`Scan`);
  `findings list` ve `workspace info`'da `Konum`, `Mod`; `workflow list`'te `DURUM` ve `sn`.
- Öneri gerekçeleri (`rules/suggestions.yaml`) ve kural bulgularının başlık/açıklamaları
  (`rules/findings.yaml`) CLI ve TUI'de arayüz dilinde gösterilir. `--json` çıktısı ve raporlar
  değişmedi (kayıttaki metin olduğu gibi).
- Envanter özeti tekil/çoğul: `+1 host`, `+2 services`.
- `orbis.i18n.pgettext`: aynı Türkçe metnin bağlama göre farklı çevirisi (tekil "Scan", sayı
  satırı "Scans"); `scripts/i18n.py` `msgctxt`'i ve kural dosyalarındaki metinleri çıkarır.
  Türkçe arayüz değişmedi.

### Docs (demo: v1.0.0rc3 kaydı)
- `docs/demo.md`: PyPI'deki 1.0.0rc3 ile lab'a karşı İngilizce arayüzde yeni kayıt: deep
  profili (sabit NSE ifadesi), ham argümanda NSE reddi, httpx `--favicon`, korelasyon Seviye 3
  önerisi ve onayla birleştirme, replay (özeti uyuşmayan ham çıktının reddi dahil), rapor.
  İngilizce arayüzde Türkçe kalan metinler listelendi.

### Bilinen sınırlar (1.0.0rc4)
- rc3'te açık kalan iki lab maddesi kapandı: NSE yönlendirme deneyi (127.0.0.2'ye 0 bağlantı)
  ve deep profilinin gerçek fixture'ı. Hâlâ açık: `deep` ifadesi yalnızca nmap 7.993'te
  denetlendi; desteklenen en eski nmap (7.90) denetlenmedi. Raporlar ve bazı `orbis diff`
  metinleri yalnızca Türkçe.

## [1.0.0rc3] - 2026-12-22

### KIRICI (nmap: NSE ham argümanda yasak)
- **KIRICI:** nmap'te ham argümanda (`--raw-args`) NSE artık yasak: `--script`, `--script-args`,
  `--script-args-file`, `--script-updatedb`, `--script-trace`, `--script-help` (tüm yazımları:
  tek tire, önek), `-sC`, `-A` ve kısa seçenek kümeleri (`-sVC`, `-sCV`, `-nA`, `-s C`). Önceden
  `--script` MÜDAHALECİ riskle ve yazılı güçlü onayla çalışıyordu; bu yol kaldırıldı. Hata
  iletisi nedeni söyler. Çekirdekte artık MÜDAHALECİ üreten gerçek bir ham argüman yolu yok;
  güçlü onay akışı ve kodu duruyor (topluluk plugin'leri, ör. nuclei, kullanır).
- **KIRICI:** `deep` profili `-sC` yerine `--script "default and not (external or broadcast)"`
  kullanır (argv'de tek öğe). nmap 7.993'te `-sC`'nin varsayılan kümesinden iki betik çıkar:
  **`http-open-proxy`** ve **`socks-open-proxy`**; ikisi de hedefin açık vekil olup olmadığını
  hedef üzerinden **dış bir siteye** istek yaparak sınar. `broadcast` betiği varsayılan kümede
  yok; `-sV`'nin çalıştırdığı `version` kategorisinde `external`/`broadcast` betiği yok. Profilin
  riski ve onayı değişmedi.

### Security (kapsam: dışlanmış adrese çözülen ad)
- Bir ad, açıkça **dışlanmış** bir IP'ye çözülüyorsa kapsam kararı artık **her test türünde**
  reddeder (`resolved-address-excluded: …`). Önceden yalnızca `active-discovery` sıkıydı;
  `active-web` ve `intrusive`'de karar "izin verildi" + uyarıydı. Çekirdek web araçları ve nuclei
  IP sabitlemeyle sabitlenen adresi ayrıca değerlendirdiği için tarama yine reddediliyordu; ama
  `orbis scope check` yanıltıcı biçimde izin veriyordu ve IP sabitlemeyen bir plugin dışlanmış
  hosta ulaşabilirdi. Dışlanmamış ama kapsamda olmayan çözümleme `active-web`'de uyarı kalır.

### Security (nmap: kapsam dışı trafik)
- NSE: betikler kapsam kararından geçmeyen hostlara bağlanabilir ve taramaya yeni hedef
  ekleyebilir (`newtargets`, `external`, `broadcast`). Ham argümanda yasak (yukarıda); çekirdek de
  her nmap komutunda yalnızca yerleşik adaptörün `deep` profilindeki sabit ifadeyi kabul eder
  (plugin'den ya da profilden gelen başka bir `--script`, `-sC`, `-A` reddedilir).
- nmap ham argümanında `--proxies` (trafik vekil sunucudan geçer) ve `--dns-servers` (DNS
  sorguları kapsam dışı sunuculara gider) yasak.

### Security (ham argüman: getopt önekleri)
- nmap ve whatweb'de yasak uzun seçenek ham argümanda **önekiyle** (`--datad`, `--plug`,
  `--input`) ya da nmap'te **tek tireyle** (`-datadir`, `-excludefile`) yazılınca denetimden
  geçiyordu: nmap (getopt_long_only) ve whatweb (Ruby GetoptLong) tek anlamlı öneki kabul eder.
  Denetim artık en az iki karakterlik adı yasak uzun seçeneğin öneki olarak da yakalar; aracın
  kendi izinli seçenekleri (KB'deki yazımlar: `--exclude`, `--cookie`) ve tek harfli kısa
  seçenekler hariç. KB'si olmayan getopt tarzı plugin'lerde denetim daha katıdır.

### Security (ham argüman: tire sayısı)
- ffuf, httpx, dnsx ve gobuster'da (ve aynı `raw_flag_style: exact`'i kullanan plugin'lerde, ör.
  nuclei) yasak bir bayrak ham argümanda **farklı tire sayısıyla** yazılınca (`--x`, `--proxy`,
  `-output`) denetimden geçiyordu. Bu araçlar tek ve çift tireyi aynı sayar; denetim artık bayrak
  adını tire sayısından bağımsız karşılaştırır. gobuster listesine `-o` eklendi. Bulgu: v1.0
  öncesi bağımsız denetim.

### Changed (Faz 7 dal 9: v1.0.0 kapanış hazırlığı)
- `CODE_OF_CONDUCT.md`: davranış bildirimleri için **geçici** yol (Security → Report a
  vulnerability formu, başlıkta "Conduct report"); ayrı bir adres açılınca değiştirilecek.
- Harici katkıcı denemesi (`docs/contributor-trial.md`, yeni `docs/en/contributor-trial.md`)
  PyPI'deki `1.0.0rc2` ile kurulum ve `v1.0.0rc2` etiketinden şablon için güncellendi; temiz
  ortamda adım adım denetlendi (Docker lab adımı hariç). Dal G için 14 günlük süre (2027-01-03).
- `docs/release-notes-1.0.0.md`: v1.0.0 sürüm notları taslağı, iki varyantla (harici geri
  bildirim geldi / gelmedi). Sürüm `1.0.0rc2`'de kalıyor.
- PyPI sayfası: README'deki göreli bağlantılar mutlak GitHub bağlantıları oldu (PyPI'de
  kırılıyorlardı); `pyproject.toml`'a `[project.urls]`; paket açıklaması İngilizce.
- `docs/risks.md`: özet tablo başlığı ve R13–R15 durum etiketleri güncellendi.

### Fixed (belgeler)
- "`pip install orbis-recon` ön sürümü kurmaz" ifadesi yanlıştı (1.0.0rc2 CHANGELOG'u,
  `docs/releasing.md`, `docs/en/releasing.md`, `docs/en/install.md`, `release.yml` yorumu).
  Projede kararlı sürüm yokken pip ön sürüme döner: v1.0.0'dan önce `pip install orbis-recon`
  en yeni sürüm adayını kurar. PyPI'de 1.0.0rc2 ile denetlendi (`pip install --dry-run`).

### Changed (CHANGELOG parçaları)
- PR'lar artık `CHANGELOG.md`'yi değiştirmez; her PR `changelog.d/<PR-no ya da kısa-ad>.<tür>.md`
  parçası ekler (türler: `breaking` → KIRICI, `security`, `added`, `changed`, `fixed`, `docs`).
  Yalnızca sürüm PR'ı (`release/*`) `scripts/changelog.py build` ile parçaları birleştirip siler.
  Neden: her birleştirmeden sonra açık PR'lar `CHANGELOG.md`'de çakışıyordu.
- CHANGELOG bekçisi (`scripts/check_breaking.py`) artık **zorunlu `test` işinde** çalışır; ayrı
  `breaking-guard` işi kaldırıldı (zorunlu kontrol değildi, yani kırıcı değişiklik bekçisi
  birleştirmeyi durdurmuyordu). Kurallar: `CHANGELOG.md`'ye dokunan PR durur; parçasız PR durur
  (Dependabot hariç); anlık görüntü değişip bu PR'da **KIRICI** içeren parça yoksa durur;
  geçersiz parça (ad, tür, `breaking`'de KIRICI) durur; sürüm PR'ı parça bırakamaz.
- `scripts/release_check.py`: `changelog.d/`'de birleştirilmemiş parça kalırsa yayın durur.

### Docs (denetim ifade düzeltmeleri)
- Sürüm notu taslağı: "signed tags" yerine etiketleri bakımcının imzaladığı ve CI'ın imzayı
  doğrulamadığı yazıldı.
- README / README.tr: rapor `reports/` altına yazılır; başka yere ek kopya yalnızca `-o` ile.
- ADR-012 ve ADR-013 durum satırları: uygulandı (#56).
- Belge dizeleri: bugünkü workspace şeması 10; TUI mimari sınır testinin doğru yeri.

### Bilinen sınırlar (1.0.0rc3)
- `deep` profilinin betik seçimi kullanıcının kurulu nmap `script.db`'sine bağlıdır; elle
  eklenmiş ya da yanlış etiketlenmiş bir betiği yakalamaz. İfade yalnızca nmap 7.993'te
  denetlendi; desteklenen en eski nmap (7.90) denetlenmedi.
- NSE'nin HTTP yönlendirme kuralı kaynaktan okundu (IP'yle taranınca yalnızca aynı host ve
  port); 127.0.0.1 → 127.0.0.2 lab deneyi ve nmap lab fixture'larının gerçek çıktıyla
  yenilenmesi Docker lab'ında yapılmadı.

## [1.0.0rc2] - 2026-12-20

İkinci sürüm adayı. **rc1'den tek fark yayın iş akışıdır**; orbis'in kodu, şemaları, CLI'ı ve
belgelerinin içeriği rc1 ile aynıdır (bilinen sınırlar için aşağıdaki [1.0.0rc1] bölümü
geçerlidir). Amaç: `orbis-recon` adını gerçek PyPI'de bir ön sürümle sahiplenmek.

### Changed (Faz 7 dal 7: ön sürümler PyPI'ye de)
- `release.yml`: ön sürüm etiketleri (a, b, rc) önce TestPyPI'ye yüklenir ve orada doğrulanır;
  ancak **bu iki iş başarılıysa** ayrıca PyPI'ye yüklenir (`pypi` environment'ının kendi onayıyla).
  Çalışma iptal edilirse yayın başlamaz. Kararlı sürümler eskisi gibi doğrudan PyPI'ye.
  Etiket-sürüm eşleşmesi ve `verify` denetimi değişmedi.
- PyPI yayın sonrası doğrulaması da `--no-deps` ile kurar, bağımlılıkları ayrıca PyPI'den kurar;
  attestation doğrulaması ve duman testi (`orbis doctor` dahil) aynı.
- Yayın belgesine ön sürüm kuralı ve yank süreci eklendi. *(Düzeltildi: burada önce
  "`pip install orbis-recon` ön sürümü kurmaz" yazıyordu; yanlış. Kararlı sürüm yokken pip ön
  sürüme döner, bkz. [Unreleased].)*

## [1.0.0rc1] - 2026-12-20

v1.0.0'ın ilk sürüm adayı. Yalnızca **TestPyPI**'ye yayımlanır (PyPI'ye değil); kararlılık
taahhüdü ([docs/stability.md](docs/stability.md)) bu sürümden itibaren geçerlidir ama v1.0.0'a
kadar ön sürüm olarak denenir.

### Bilinen sınırlar
- **Plugin'ler tam yetkili koddur** (R7): onay bir kapıdır, yalıtım değildir. Plugin host ve
  Linux sandbox (ADR-010, ADR-011) v1.1'de.
- **Kapsam atlatma** (R13) kısmen azaltıldı: çekirdek her `CommandSpec`'i yeniden doğrular
  (ADR-013); süreç içi **kötü niyetli** bir plugin bu doğrulamayı da değiştirebilir.
- **Plugin bağımlılık ağacı** (R14) onay ve `verified` özetine dahil değil.
- **Araçların kendi ağ yoklamaları** (R15): bazı araçlar kapatılamayan bir dış DNS yoklaması
  yapar; belgelendi.
- **Harici katkı doğrulanmadı:** "başka bir geliştirici çekirdeğe dokunmadan adaptör yazabiliyor"
  maddesi (Faz 6, dal G) harici geri bildirim bekliyor.
- Her çekirdek araç için **tek bir sürümün** gerçek lab çıktısı fixture olarak var (Nmap 7.993,
  FFUF 2.1/v2.3.0, WhatWeb 0.6.4, httpx 1.13.0, Gobuster 3.8.2, DNSx 1.3.1).
- Raporlar ve bazı `orbis diff` metinleri yalnızca Türkçe.
- Yalnızca Linux test edilir (CI: Ubuntu).
- İsteğe bağlı yerel AI bu sürümde yok (karar 2026-12-16; ADR-014 taslağı).

### Added (Faz 7 dal 7: yayın süreci)
- `.github/workflows/release.yml`: yalnızca `v*` etiketinden; `verify` (etiket biçimi,
  `pyproject.toml`, `orbis.__version__` ve CHANGELOG başlığı aynı sürüm) → `build` (sdist +
  wheel, temiz venv'de duman testi) → ön sürümler TestPyPI'ye, kararlı sürümler PyPI'ye.
  Yalnızca trusted publishing (jeton yok), PEP 740 attestation'ları, onaylı `testpypi`/`pypi`
  environment'ları. Yayın sonrası: dizindeki dosyalar derlenenle aynı mı (sha256), attestation
  doğrulaması (`pypi-attestations`), temiz kurulum ve duman testi; TestPyPI'den `--no-deps`,
  bağımlılıklar yalnızca PyPI'den.
- `scripts/release_check.py`, `scripts/release_smoke.sh`, `scripts/release_verify.py`.
- `docs/releasing.md`, `docs/en/releasing.md`: sürüm kontrol listesi, hesap ayarları,
  `--require-hashes` ile kurulum.

### Added (Faz 7 dal 8: İngilizce belgeler tamamlandı)
- Onaylanan çeviri listesi: `SECURITY.md` ve `CONTRIBUTING.md` iki dilli; `docs/en/plugins.md`,
  `docs/en/knowledge-base.md`, `docs/en/cli.md`, `docs/en/lab.md`, `docs/en/third-party.md`;
  plugin şablonu README iki dilli; ADR-014 taslağı (isteğe bağlı AI modülü, kod yok).
- Kurulum sayfasının işaretli komutları CI'da (`guide-walk`) İngilizce arayüzle yürünür; CI'da
  yürünen her belgenin işaretli blok taşıdığını denetleyen test.
- Türkçe belgelerde eski bilgiler düzeltildi: `plugins.md` (rehber/SDK, izolasyon, `verified`
  doğrulaması; `E2009`), `cli.md` (KB çıktısı artık iki dilli).

### Added (Faz 7 dal 8: mimari genel bakış)
- `docs/en/architecture.md`: ana parçalar ve paketleri, bir taramanın akışı (önizleme → onay →
  çalıştırma → ayrıştırma → türetme), workspace'te verinin yeri, tasarımı bir arada tutan
  kurallar (tek süreç kapısı, kapsam kararı, varsayılan ret, plugin çıktısına güvenmeme). İngilizce
  README'den bağlantı.

### Added (Faz 7 dal 8: İngilizce plugin rehberi, 2/2)
- `docs/en/plugin-guide/` 06–10 (KB, test, yayın, güven, verified); İngilizce rehber artık tam.
  Türkçe rehberde iki eski bilgi düzeltildi: sözleşme kuralı sayısı 15 (07; "14" yazıyordu) ve
  ADR-012/013'ün Faz 7 dal 2'de uygulandığı (09; "uygulanacak" yazıyordu). 06'ya plugin KB'sinin
  `en:` bloğu eklendi.

### Added (Faz 7 dal 8: İngilizce plugin rehberi, 1/2)
- `docs/en/plugin-guide/`: giriş ve 01–05 bölümleri (başlangıç, manifest, adaptör, parser,
  coverage). 06–10 şimdilik Türkçe sayfalara bağlanır. 01'in komutları CI'ın `guide-walk`
  işinde İngilizce arayüzle de yürünür; iki dilin komutları aynı olmak zorunda (`PAIRS`).

### Added (Faz 7 dal 8: İngilizce kararlılık taahhüdü)
- `docs/en/stability.md`: `docs/stability.md`'nin İngilizcesi (taahhüt edilen 7 yüzey, 8 komutun
  `--json` kuralları, taahhüt dışı olanlar, KB "desteklenen parametreler", kırıcı değişiklik
  süreci). İki dil birbirine bağlı; İngilizce README ve kurulum sayfası İngilizcesine bağlanır.

### Changed (Faz 7 dal 8: İngilizce README, kurulum, hızlı başlangıç)
- `README.md` artık İngilizce; Türkçesi `README.tr.md` (birbirine bağlı). PyPI açıklaması da
  `README.md`'dir.
- Yeni: `docs/en/install.md` (kurulum, test edilen araç sürümleri, araç yolu, wordlist, dil,
  root), `docs/en/quickstart.md` ve `docs/quickstart.md` (yerel lab ile ilk tarama).
- Hızlı başlangıcın işaretli komutları CI'ın `integration` işinde, lab'a karşı, temiz ortama
  kurulan wheel ile iki dilde yürünür; iki dilin komutları aynı olmak zorunda (`PAIRS`).
  `scripts/guide_walk.py`: `--in-repo` ve araç yolları (`ORBIS_TOOLS_*_EXECUTABLE`) aktarımı.

### Changed (Faz 7 dal 8: CLI yardım metinleri)
- `--help`'te açıklaması boş olan 32 seçenek ve alt komut ile yalnızca "[zorunlu]" gösteren 19
  argüman artık açıklamalı, Türkçe ve İngilizce (`scan run/web`, `suggest run`, `scope`,
  `assets`, `workflow`, `kb`, `config`, `workspace use`, `--version`). `--timeout`'un yardımı
  çevrilmiyordu ("Saniye"); düzeltildi. CLI başvurusu yeniden üretildi.

### Added (Faz 7 dal 8: CLI başvurusu)
- `docs/cli-reference.md` ve `docs/en/cli-reference.md`: tüm komutlar, argümanlar ve seçenekler,
  `--help` ile aynı metinlerden üretilir (`scripts/cli_reference.py`). Bir komut ya da yardım
  metni değişip belge yeniden üretilmezse test kırılır.

### Added (Faz 7 dal 8: belge yürüyüşü)
- `scripts/guide_walk.py` artık herhangi bir belgeyi yürür: `--doc` (birden çok) ve `--lang`
  (`ORBIS_LANG`). Lab güvencesi genişledi: işaretli bloklardaki her `orbis` satırında
  127.0.0.1 dışında hedef, `target=` girdisi, URL ya da IPv4 adresi reddedilir (önce yalnızca
  `orbis scan run`'ın hedefi denetleniyordu). Türkçe ve İngilizce belge eşlerinin aynı komutları
  taşıdığını denetleyen test (`PAIRS`; yorumlar hariç).

### Security (whatweb ham argümanları)
- whatweb'de ham argümanda artık yasak: `--proxy` ve `--proxy-user` (trafik vekil sunucudan
  geçer; parola komut satırında), `--cookie-jar` (dosya okur ve yazar), `--log-mongo-username`
  ve `--log-mongo-password` (MongoDB günlüğü zaten yasaktı; kimlik bilgileri).

### Added (Faz 7 dal 4: whatweb KB)
- whatweb için 43 KB girdisi (54 yazım), Türkçe ve İngilizce: profildeki ve orbis'in eklediği
  bayraklar, ham argümanda yasak 30 bayrak (her biri nedeniyle: hedef değiştirme, eklenti
  yükleme, günlük ve veritabanı çıktıları, vekil sunucu, çerez dosyası), izin verilen 12 yaygın
  seçenek. Kurulu WhatWeb 0.6.4 `--help` çıktısıyla doğrulandı; `-a 1` artık "gizli" (stealthy)
  diye anlatılıyor (yardımda "pasif" değil).

### Security (gobuster ham argümanları)
- gobuster'da ham argümanda artık yasak: `--proxy` (trafik vekil sunucudan geçer),
  `--discover-pattern`/`--pd` ve `--extensions-file`/`-X` (dosya okur),
  `--client-cert-p12-password`/`--ccp12p` (komut satırında sır).

### Added (Faz 7 dal 4: gobuster KB)
- gobuster için 38 KB girdisi (73 yazım), Türkçe ve İngilizce: `dir` kipi, profillerdeki ve
  orbis'in eklediği bayraklar, ham argümanda yasak 22 bayrak (her biri nedeniyle), izin verilen
  21 yaygın seçenek. Kurulu gobuster 3.8.2 `dir --help` çıktısıyla doğrulandı; `-m` için
  yardımdaki açıklama hatalı (başka bayrağın metni), girdide not düşüldü.

### Security (ffuf ham argümanları)
- ffuf'ta ham argümanda artık yasak: `-x` ve `-replay-proxy` (trafik vekil sunucudan geçer),
  `-preflight` ve `-postflight` (dosyadaki ham isteği her istekten önce/sonra ayrıca gönderir;
  hedef kapsam kontrolünden geçmez), `-audit-log` (tüm istek ve yanıtları dosyaya yazar),
  `-cc`/`-ck` (istemci sertifikası dosyaları), `-search` (ffuf geçmişini okur), `-or` (sonuç
  yoksa çıktı dosyasını yazmaz).

### Added (Faz 7 dal 4: ffuf KB)
- ffuf için 59 KB girdisi, Türkçe ve İngilizce: profillerdeki ve orbis'in eklediği bayraklar,
  ham argümanda yasak 24 bayrak (her biri nedeniyle), izin verilen 27 yaygın seçenek (başlık,
  yöntem, eşleştirici/filtreler, kalibrasyon, durma koşulları). Kurulu ffuf (v2.3.0) `-h`
  çıktısıyla doğrulandı.

### Security (dnsx ham argümanları)
- `-all`/`-recon` ham argümanda yasak: AXFR'yi açar ve AXFR alan adının NS sunucularına
  doğrudan bağlanır (kapsam kontrolünden geçmemiş hostlar; `-axfr` zaten yasaktı).
- `-hc`/`-health-check` ham argümanda yasak: tanılama `scanme.sh`'e bağlanır (dnsx 1.3.1
  kaynağında doğrulandı).

### Added (Faz 7 dal 4: dnsx KB)
- dnsx için 45 KB girdisi (67 yazım), Türkçe ve İngilizce: profillerdeki ve orbis'in eklediği
  bayraklar, ham argümanda yasak 34 bayrak (her biri nedeniyle: çözücü platformda, AXFR ve
  izleme kapsam dışı sunuculara gider, kaba kuvvet kapsam dışı adlar üretir …), izin verilen 11
  yaygın seçenek (diğer kayıt türleri, süzme). Kurulu dnsx 1.3.1'in `-h` çıktısıyla doğrulandı.

### Added (Faz 7 dal 4: httpx KB)
- httpx için 102 KB girdisi (kısa ve uzun biçimler `aliases` ile, 170 yazım), Türkçe ve
  İngilizce:
  - profillerdeki ve orbis'in eklediği bayraklar (`-H`/`-sni` IP sabitleme dahil);
  - ham argümanda yasak 84 bayrak, her biri nedeniyle (hedef dışı istek, bulut yükleme, dosya);
  - izin verilen 39 yaygın seçenek (yoklamalar, eşleştirici/filtreler, hız, zaman aşımı).
- Her girdi kurulu httpx 1.13.0'ın `-h` çıktısıyla (ağsız ad alanında) doğrulandı; yasak
  nedenleri kaynak koduyla (ör. `-asn` → asn.projectdiscovery.io, `-hc` → scanme.sh).

### Added (Faz 7 dal 4: nmap KB)
- nmap için 56 KB girdisi, Türkçe ve İngilizce:
  - profillerdeki ve orbis'in eklediği bayraklar;
  - ham argümanda yasak 17 bayrak, her biri nedeniyle (ör. `-iR` kapsam dışı rastgele hedefler
    seçer; `-iL` hedefleri kapsam kontrolünü atlayarak dosyadan okur);
  - izin verilen 32 yaygın seçenek (tarama türleri, host keşfi, port seçimi, zamanlama, NSE).
- Her girdi kurulu nmap 7.993'ün `--help` çıktısı ya da kılavuz sayfasıyla doğrulandı
  (`verified`); belge bağlantıları nmap.org'daki ilgili bölümlere.

### Added (Faz 7 dal 4: KB şeması ve kapsam ölçütü)
- KB parametre ve araç dosyalarına isteğe bağlı alanlar (yalnızca ekleme; eski ve plugin KB'leri
  geçerli): `when_to_use`, `performance`, `see_also`, `docs` (spec 5.7), `aliases`,
  `forbidden_reason`, `since`/`until`, `verified` ve İngilizce katman `en:` (alan alan Türkçeye
  düşer; `errors.yaml` ile aynı düzen).
- Önizleme ve `orbis kb param` açıklamaları arayüz dilinde; `orbis kb param` yeni alanları
  gösterir. Önizlemedeki iki sabit metin (hedef, seçenek sonu) artık çevrilir.
- "Desteklenen parametre" tanımı ve kapsam ölçütü `docs/stability.md`'de; girdi yazma rehberi
  `docs/knowledge-base.md`. `scripts/kb_coverage.py` araç başına kapsam raporu yazar.
- `tests/unit/test_kb_lint.py`: çekirdek KB sıkı şemaya uyar, takma adlar tekil, `see_also`
  çözülür, `docs` resmi alan adında https; hiçbir çekirdek profilde "açıklama yok" çıkmaz (tr ve
  en); tamamlanan araçlar eksiksizdir (araç PR'larıyla dolar).

### Security (httpx ham argümanları)
- httpx'te hedef dışına istek gönderen ya da dosya okuyup yazan bayraklar artık ham argüman
  olarak reddediliyor (kısa ve uzun biçimler; httpx 1.13.0 yardımında doğrulandı):
  - başka hostlara istek: `-tls-probe`, `-csp-probe` (sertifika/CSP'den çıkarılan alan adları),
    `-pa` (adın tüm IP'leri), `-favicon` (sayfadaki bağlantıyı izler), `-ss` ve
    `-system-chrome` (başsız tarayıcı üçüncü taraf kaynakları yükler), `-proxy`, `-r`
    (özel çözücüler), ProjectDiscovery bulutuna yükleme (`-pd`, `-pdu`, `-tid`, `-aid`,
    `-aname`, `-ac`), `-up` (güncelleme), `-asn` (hedef IP'leri ProjectDiscovery'nin ASN
    servisine gider), `-kb`, `-fpt`, `-fep` (sayfa sınıflandırma modelini huggingface.co'dan
    indirir), `-hc` (tanılama `scanme.sh`'e bağlanır), `-hae` (HTTP API sunucusu açar);
  - dosya okuma/yazma: `-oa`, `-md`, `-rdb`, `-rdbc`, `-fepp`, `-profile-mem`,
    `-store-chain`, `-svrc`, `-cff`, `-ptm`, `-sf`, `-path`, `-allow`, `-deny`, `-im`,
    `-vhost-input`.
- Ret iletisi artık bayrağın neden yasak olabileceğini doğru söylüyor (yalnızca dosya değil) ve
  `orbis kb param` komutunu gösteriyor.

### KIRICI (Faz 7 dal 6: büyük workspace'ler)
- **KIRICI (yalnızca geri göç yok):** şema 10, yalnızca yeni dizinler, mevcut tablo ve
  sütunlarda değişiklik yok. Göç `0010_large_workspace_indexes` dört dizin ekler
  (`ix_obs_scan`, `ix_eo_observation`, `ix_coverage_scan`, `ix_evidence_scan`); test, 0009 ve
  0010'daki her tablonun sütun, yabancı anahtar ve dizinlerini karşılaştırır. v0.6+
  workspace'leri açılışta yedek alınarak göç eder; göç edilmiş bir workspace eski orbis
  sürümleriyle açılamaz (geri göç desteklenmez, `docs/stability.md`).

### Changed (Faz 7 dal 6: performans, spec R8)
- Taramadan sonra türetme **artımlı**: bulgular yalnızca yeni gözlemlerden, çelişki ve
  gösterilen değerler yalnızca o gözlemlerin dokunduğu servis ve teknolojiler için yeniden
  değerlendirilir (önceden her taramada tüm workspace). Kapsam durumları her seferinde tümüyle
  hesaplanır. Eşdeğerlik Hypothesis ile sınanır: parça parça içe aktarma = tek seferde;
  artımlı = tam yeniden hesap.
- Rapor (md, html, json) **akışlı** yazılır; çıktı bayt bayt aynıdır (mevcut golden'lar ve
  `report-v1` şeması değişmedi; yeni test akışlı çıktıyı `build_model()` + `render()` ile
  karşılaştırır).
- TUI: pano değişiklik satırını beklemez; varlık ağacı (200 host) ve bulgu tablosu (500 bulgu)
  sayfa sayfa; ekranlar tüm rapor modelini kurmaz.
- Çelişki iddialarının sırası belirlenimci (gözlem zamanı, kayıt zamanı, kimlik).
- Zamanı olmayan gözlemde (ör. httpx) türetme gözlemin kaydedildiği anı kullanır (önceden
  türetme anı); yeniden türetme aynı zamanları verir.

### Added (Faz 7 dal 6)
- `orbis workspace rebuild`: türetilmiş her şeyi tüm gözlemlerden yeniden hesaplar (envanter,
  kapsam, çelişki, bulgu); kullanıcı kararlarını korur.
- `--limit` / `--offset`: `findings list`, `assets list`, `history` (`--offset`). Varsayılanlar
  ve `--json` şemaları değişmedi (yalnızca ekleme).
- `scripts/bench/`: tohumlu sentetik büyük workspace üreteci ve ölçüm koşucusu (süre + zirve
  bellek, işlem başına ayrı süreç). Büyük veri depoda yok. **Performance trend** iş akışı
  (haftalık ve elle): kapı değil, eğilim; sonuç artefakt olarak.
- Hedefler ve ölçümler: `docs/performance.md`.

### KIRICI (Faz 7 dal 5: korelasyon Seviye 3)
- **KIRICI (yalnızca geri göç yok):** şema 9, yalnızca yeni tablo, mevcut tablolarda değişiklik
  yok. Göç `0009_correlation_suggestions` yalnızca `correlation_suggestions` tablosunu ekler; test,
  0008 ve 0009'daki her mevcut tablonun sütun, dizin ve yabancı anahtarlarını karşılaştırır. v0.6+
  workspace'leri açılışta yedek alınarak göç eder; göç edilmiş bir workspace eski orbis
  sürümleriyle açılamaz (geri göç desteklenmez, `docs/stability.md`).

### Added (Faz 7 dal 5: korelasyon Seviye 3, spec 8.2)
- `orbis assets suggestions [--state open|accepted|rejected|all]`, `accept <ID> [--canonical]`,
  `reject <ID>`: "bu iki kayıt aynı varlık olabilir" önerileri. Hiçbir zaman kendiliğinden
  birleştirmez. Ayrıntı ve eşik: `docs/correlation-l3.md`.
  - **Eşik:** en az iki bağımsız güçlü işaret: TLS sertifika parmak izi, kök sayfa gövde özeti
    (200, ≥ 256 bayt), favicon özeti. Zayıf işaretler (başlık, `Server`, port kümesi) tek başına
    öneri üretmez. İkiden fazla kayıtta görülen değer zayıfa düşer.
  - **Kabul** `assets merge` yoludur; birleştirme ve karar aynı veritabanı işleminde yazılır.
    **Ret** kalıcıdır.
  - Öneri hiçbir taramanın, workflow'un ya da kapsam kararının girdisi değildir (testli).
  - Öneri hesabı ağ kullanmaz (ağsız ad alanı testi).
  - TUI Varlıklar ağacında açık öneriler listelenir.
- `httpx_jsonl@2`: `@1`'in gözlemlerine yalnızca `body_sha256`, `tls_fingerprint_sha256`,
  `tls_subject_cn`, `tls_subject_an`, `tls_issuer_cn`, `tls_self_signed` ve `favicon_sha256`
  ekler. Alan adları lab'a karşı yakalanmış gerçek httpx v1.13.0 çıktısından. `@1` değişmeden
  kayıtlı; replay ikisini de doğrular.
  - `favicon_sha256` yalnızca durum 200 + `image/*` + boyut sınırı içindeki `/favicon.ico`
    yanıtından; 404/yönlendirme/HTML sayılmaz.
- httpx profilleri `-hash sha256` (ek istek yok) ve `-tls-grab` (yalnızca hedefle el sıkışma)
  ile çalışır.
- `orbis scan web --tool httpx --favicon`: her URL'nin aynı kökenindeki `/favicon.ico` ayrı bir
  hedef olarak eklenir; kendi kapsam kararından ve ADR-013 doğrulamasından geçer. httpx
  `-favicon` kullanılmaz (sayfadaki bağlantıyı başka hostlardan isteyebilir).
- Eski taramaların ham çıktısı Seviye 3 işaretlerini taşımaz: öneriler yalnızca yeniden taranmış
  kayıtlar içindir.
- KIRICI değil — yalnızca ekleme: `tests/compat/snapshots/schemas/cli-assets-suggestions.json`
  (yeni `--json` şeması; mevcut şemalar değişmedi).
- Lab:
  - uygulama A `127.0.0.1:18443` ve `127.0.0.2:18443` (aynı sertifika/içerik/favicon),
    uygulama B `127.0.0.2:18444`;
  - TLS sertifikaları lab açılırken `lab/gen-certs.sh` ile üretilir, depoya commit edilmez;
  - lab hedefleri açık bir adres:port listesidir; `127.0.0.0/8`'in tamamı serbest değildir
    (ağ bekçisi ve entegrasyon kapsamı).
- `tests/compat/workspaces/schema8-replay`: replay içeren dondurulmuş şema 8 workspace'i.

### CI (araç kurulumu)
- Yeni `tools` işi lab araçlarını bir kez hazırlıyor, her birini kendi önbellek anahtarıyla
  (araç + sürüm + Go sürümü + runner OS) yazıyor; `integration` yalnızca önbellekten alıyor,
  önbellek yoksa düşüyor. Önbellek varken hiçbir şey indirilmiyor.
  - **ffuf:** GitHub release ikilisi (v2.3.0), SHA-256 sabit (release checksum dosyasından);
    uyuşmazsa adım düşüyor.
  - **ProjectDiscovery araçları** (httpx 1.13.0, dnsx 1.3.1, nuclei 3.11.1): `go install`
    kalıyor. Release ikililerinde Go modül bilgisi yok ve orbis sürümlerini oradan okuyor.
  - İndirme ve `go install` 3 denemeli (10 s, 30 s); modül doğrulaması açık. Neden:
    proxy.golang.org "stream error: INTERNAL_ERROR" ile `go install` düşmüştü.
  - Go sürümü sabit: 1.27.5.
  - Kurulum sonrası `scripts/ci/check_tool_versions.py`, orbis'in sağlık denetiminin her araç
    için beklenen sabit sürümü okuduğunu doğruluyor (sürüm kayması bekçisi).

### CI (lab imajları)
- Lab imajları (`lab/docker-compose.yml`) etiket + çoklu mimari dizin özetiyle sabit:
  `nginx:1.27-alpine`, `coredns/coredns:1.12.1`, `linuxserver/openssh-server:latest`.
  `tests/unit/test_workflow_pins.py` her imajın özetle sabit olduğunu denetliyor. Güncelleme
  yöntemi `docs/third-party.md`'de.
- Entegrasyon işinde Docker Hub girişi: `docker/login-action` v4.8.0 (commit SHA ile sabit).
  Yalnızca `DOCKERHUB_TOKEN` sırrı tanımlıysa çalışıyor; yoksa adım atlanıyor ve çekme kimliksiz
  yapılıyor. Kullanıcı adı `DOCKERHUB_USERNAME` değişkeninden. Neden: 2026-12-16'da CI'da
  `coredns/coredns:1.12.1` çekimi "authentication required - incorrect username or password"
  ile reddedildi.

### Security (sağlık denetimi: geri dönüş yok, httpx)
- `tool.go_module` verilmişse sürüm **yalnızca** ikilinin Go yapı bilgisinden okunuyor; yapı
  bilgisi yoksa ikili çalıştırılmıyor (önceden ağsız ad alanında çalıştırılıyordu).
  - Go ikilisi değil ya da başka modül: "beklenen araç değil" (hata). Ör. Python `httpx` CLI'ı
    önceden çıktısından, şimdi çalıştırılmadan ayırt ediliyor.
  - Sürümsüz (`(devel)`): "sürüm bilinmiyor" (uyarı).
  - Dağıtım paketlerinin basit `exec` sarmalayıcısı (Kali `/usr/bin/nuclei`) bir düzey
    izleniyor; Go sözde sürümleri `X.Y.Z` ile karşılaştırılıyor.
- Çekirdek **httpx** adaptörü de `go_module` kullanıyor: ProjectDiscovery httpx `-version`'da
  dnsx gibi `[2001:4860:4860::8888]:53`'e UDP connect yapıyor (ölçüldü). dnsx ve httpx'in sürüm
  komutuna `-duc` eklendi (çalıştırılırsa güncelleme denetimi kapalı).
- Tarama önizlemesindeki (dry-run dahil) araç sürümü de sağlık denetimiyle aynı yoldan geliyor.
  Önceden `ScanService._tool_version` her araçta `version_command`'ı doğrudan çalıştırıyordu;
  böylece önizleme bile dnsx/httpx/nuclei/subfinder'ı ağa çıkarabiliyordu.
- Plugin rehberi ve `docs/plugins.md`: "sağlık denetimi ağ bağlantısı kurmaz" kuralı.
- **Topluluk plugin'leri:** `orbis-nuclei` ve `orbis-subfinder` 0.1.1. Sağlık denetimleri ağ
  bağlantısı kurmuyor: sürüm `go_module` ile ikiliden okunuyor, araç çalıştırılmıyor; sürüm
  komutuna `-duc` eklendi. `nuclei -version` (3.11.x) ve `subfinder -version` (2.17.0) başlangıçta
  `[2001:4860:4860::8888]:53`'e UDP connect yapıyordu (ölçüldü; veri yok). Yeni manifest alanı
  nedeniyle `go_module` destekleyen orbis gerekir (#60 sonrası).
- Test: kayıtlı tüm adaptörlerin (çekirdek, topluluk, şablon, SDK örneği; glob ile, yeni plugin
  otomatik kapsanır) sağlık denetimi ağsız ad alanında sıfırdan çalıştırılıyor; hiçbirinde dış
  bağlantı denemesi yok (`tests/integration/test_health_offline.py`).

### Security (sağlık denetimi ağa çıkmaz)
- **dnsx sağlık denetimi artık hiçbir ağ bağlantısı denemiyor.** `dnsx -version` (ve `-h`;
  `-duc` kapatmıyor) başlangıçta `[2001:4860:4860::8888]:53`'e (Google DNS) UDP `connect`
  yapıyordu. Veri gönderilmiyordu, ama bir bağlantı denemesiydi.
  - Bu çağrı `orbis doctor`'da ve **her tarama ya da içe aktarmadan sonra** gösterilen
    önerilerin hesaplanmasında çalışıyordu.
  - Artık sürüm, ikilinin Go yapı bilgisinden okunuyor ve araç çalıştırılmıyor.
  - Yapı bilgisi yoksa sürüm komutu yalnızca boş bir ağ ad alanında çalışıyor; o da yoksa araç
    hiç çalıştırılmıyor (uyarı).
  - Manifeste isteğe bağlı `tool.go_module` ve `tool.version_probe_offline` alanları eklendi.
    KIRICI değil — yalnızca ekleme: `tests/compat/snapshots/schemas/plugin-manifest-v1.json`.
  - Test: ağsız ad alanında, sıfırdan sağlık denetimi bağlantı denemesi yapmıyor
    (`tests/integration/test_health_offline.py`).

### KIRICI (Faz 7 dal 3: replay)
- **KIRICI:** workspace şeması 7 → 8 (göç `0008_replays`: `replays` tablosu,
  `observations.replay_id`). v0.6+ workspace'leri açılışta otomatik göç eder, göçten önce yedek
  alınır. Göç edilmiş bir workspace eski orbis sürümleriyle açılamaz (geri göç desteklenmez;
  `docs/stability.md`).

### Added (Faz 7 dal 3: Replay Mode, spec 5.9)
- `orbis replay <tarama> [--parser kimlik@sürüm]`, `replay diff`, `replay apply`, `replay list`.
  Saklanan ham çıktı hedefe dokunmadan yeniden ayrıştırılır; yeni gözlemler ayrı bir replay
  kimliğiyle (`P-0001`) saklanır, envanter değişmez.
  - `diff`: `(type, subject_key)` anahtarıyla eklenen, kaybolan ve değişen gözlemler (değişen
    nitelik adlarıyla); `--json` ile de.
  - `apply` (onaylı): yeni gözlemler etkin olur ve envanter yeniden türetilir; eski gözlemler
    silinmez, replay kimliğinde kalır. Yalnızca eski gözlemlerde olan varlıklar envanterde kalır.
  - Ham çıktının SHA-256'sı replay öncesi doğrulanır; uyuşmazlık ya da eksik dosyada replay
    reddedilir (yeni hata kodu `E6003`). Parser çıktısı ADR-013'teki gibi doğrulanır.
  - Replay ağ kullanmaz: test, ağsız ad alanında hiçbir dış bağlantı denemesi olmadığını
    doğrular.
- `command.json`'a IP sabitlemeli taramalarda `url_pins` eklendi (yalnızca ekleme): replay
  sabitlenmiş URL'leri özgün ada çevirebilsin diye. Eski kayıtlarda yoksa replay uyarır.
- KIRICI değil — yalnızca ekleme: `tests/compat/snapshots/error-codes.json`'a `E6003` eklendi.

### Fixed
- Testler: TUI testleri animasyonsuz çalışıyor (`TEXTUAL_ANIMATIONS=none`, `tests/conftest.py`).
  `settle`'ın teşhisi CI'daki zaman aşımını gösterdi: sekme alt çizgisi animasyonu
  (`highlight_start`, `highlight_end`) zamanlayıcı etkinken 30 s tamamlanmadı (yerelde bir kez
  970 s). Kök neden Textual'ın animatör zamanlayıcısında; bulunamadı. Animasyonsuz modda alt
  çizgi doğrudan son konumuna gidiyor, ekran görüntüleri aynı. Uygulamanın kendi davranışı
  değişmedi.
- Envanter türetmesi, veritabanından okunan (saat dilimsiz) gözlem zamanlarını da açık UTC ile
  karşılaştırıyor. Önceden yalnızca yeni oluşturulan satırlar türetildiği için görülmüyordu;
  replay apply ile ortaya çıktı.

### Security (Faz 7 dal 2: plugin sertleştirmesi)
- **ADR-013 uygulandı:** çekirdek, plugin'in ürettiği komutu çalıştırmadan önce yeniden
  doğruluyor (`orbis.core.plugin_guard`). Denetlenenler:
  - `argv[0]` beklenen araç mı;
  - hedefler istenen hedeflerin alt kümesi mi ve yalnızca hedef yerinde mi; hedef benzeri bir
    değer (IP, CIDR, URL, ad) yalnızca hedef yerinde ya da çekirdeğin eklediği bir değer olarak
    görünebilir;
  - plugin girdi/çıktı dosyası bayrağı ekliyor mu; kullanıcının ham argümanları çekirdekte
    yeniden denetleniyor;
  - risk ve test türü manifestten düşük mü (test türü yalnızca `intrusive`'e yükseltilebilir);
  - ortam değişkenleri ve çıktı yolları izinli mi.

  Geçmeyen komut çalıştırılmaz: yeni hata kodu `E2009`, tarama `REJECTED`. Parser çıktısı da
  doğrulanıyor: bilinmeyen tür, eksik zorunlu nitelik, JSON'a gitmeyen ya da sınırı aşan
  gözlemler kaydedilmez, ayrıştırma `PARTIAL` olur, gözlem sayısı sınırlı (100 000). Mevcut 4
  örnek plugin ve 6 çekirdek adaptör değişmeden geçiyor.
- **ADR-012 uygulandı:** `verified.yaml`'da her incelenen sürüm kurulu dosyaların özetini
  (`files_sha256`), wheel özetini (`wheel_sha256`) ve yayıncıyı (`publisher`) taşıyor.
  - Yüklemede kurulu dağıtımın `.py`/`.yaml` dosyaları özetlenip karşılaştırılıyor (ağ yok).
  - Özet uyuşmazsa plugin `community` olur ve onay, o kuruluma bağlanarak yeniden istenir.
  - `plugin install`, wheel özeti varsa hash sabitli kurulum satırını öneriyor.
  - Bakımcı aracı: `scripts/verified_entry.py`.
  - **Davranış değişikliği:** eski liste biçimindeki (`versions: ["1.0"]`) ya da özeti olmayan
    kayıt artık `verified` sayılmıyor. Kayıt bugün boş; etkilenen kurulum yok.
- **SDK015 ("host'a hazır" sözleşme):** `orbis plugin test`, her profilin `CommandSpec`'inin
  ve her fixture'ın gözlemlerinin JSON'a gidip aynen geri geldiğini denetliyor
  (`orbis.plugins.wire`). `plugin_api` "1" belgesine "plugin kodu ayrı bir süreçte
  çalıştırılabilir" maddesi eklendi (docs/plugins.md). Böylece ADR-010 (v1.1) `plugin_api`
  "1"i kırmadan gelebilir. Mevcut 4 örnek plugin değişmeden geçiyor. Sözleşme kuralı sayısı
  14 → 15.
- Manifeste isteğe bağlı `permissions:` bölümü (ADR-011 biçimi: `network`, `read`, `write`,
  `env`, `subprocess`). v1.0'da bildirimsel: `orbis plugin install` onaydan önce, kodu içe
  aktarmadan gösteriyor. Uygulanması v1.1'de (ADR-010/011). `env`'de beyan edilen değişkenler
  ADR-013 ortam denetiminde izinli sayılıyor; tehlikeli adlar yine reddediliyor.
- KIRICI değil — yalnızca ekleme: `tests/compat/snapshots/error-codes.json`'a `E2009`,
  `tests/compat/snapshots/schemas/plugin-manifest-v1.json`'a isteğe bağlı `permissions` eklendi.

### KIRICI (v1.0 öncesi `--json` düzeltmeleri)
- **KIRICI:** `orbis --json scope check` artık JSON veriyor: `target`, `test_type`, `allowed`,
  `reason`, `matched_rules`, `resolved_addresses`, `warnings`. Önceden `--json` yok sayılıp insan
  okunur metin basılıyordu. Çıkış kodları değişmedi (izin 0, ret 3).
- **KIRICI:** `--json` çıktılarındaki zaman damgaları ISO 8601 ve açık UTC: `2026-12-16T11:57:49.707413Z`.
  Önceden `str(datetime)` biçimindeydi (`2026-12-16 11:57:49.707413`: boşluklu, saat dilimsiz).
  Etkilenen alanlar: `history.created_at`, `assets list` içindeki `first_seen`/`last_seen`,
  `findings list` içindeki `first_seen`/`last_seen` ve diğer `--json` komutlarındaki tüm zaman
  damgaları.
- **KIRICI:** JSON raporda (`report-v1`) tüm zaman damgaları açık UTC (`…Z`). Önceden yalnızca
  `generated_at` öyleydi; veritabanından gelenler (`created_at`, `first_seen`, `last_seen` …)
  saat dilimsiz yazılıyordu. Şema (`report-v1.json`) değişmedi; değerler artık şemadaki
  `date-time` biçimine (RFC 3339) uyuyor. HTML ve Markdown görünümü değişmedi.
- **KIRICI:** `orbis --json workflow status` (liste) `workflow` alanını tekil görünümle aynı
  biçimde veriyor: `web-recon-basic@1`. Önceden listede yalnızca kimlik vardı (`web-recon-basic`),
  tekil görünümde `kimlik@sürüm`.
- **KIRICI:** `orbis --json workflow status <çalışma>` ve `workflow run`/`approve` çıktılarında
  gerekçe yoksa `reason` artık `null`; önceden boş metindi (`""`). Diğer `--json` çıktılarındaki
  "yok" değerleriyle (ör. `scan`'deki `rejection`) aynı.

### Added
- `docs/stability.md`: v1.0'dan itibaren taahhüt edilen ve edilmeyen yüzeyler, `--json` kuralları,
  kırıcı değişiklik süreci. README'den bağlantı.
- `docs/schemas/cli-*.json`: 7 komutun `--json` şeması (`scan`, `history`, `assets list`,
  `findings list`, `scope check`, `plugin list`, `workflow status`). Her komutun boş ve dolu
  workspace'teki çıktısı şemaya karşı doğrulanır (`tests/unit/test_cli_json_schemas.py`).
- `tests/compat/`: uyumluluk bekçileri. Anlık görüntüler (`tests/compat/snapshots/`): `orbis.sdk`
  yüzeyi (`__all__`, imzalar, enum üyeleri, sabitler), yayımlanmış 9 şema (manifest, rapor,
  7 CLI), çıkış kodları ve `E####` listesi. Kural: ekleme serbest, silme ve değiştirme kırar.
  v0.6.0 koduyla üretilmiş küçük bir workspace (`tests/compat/workspaces/v0.6.0`,
  `generate.sh`) güncel kodda açılır ve sorgulanır; ek bir göçle yedeğin alındığı ve verinin
  korunduğu doğrulanır. KIRICI değil — yalnızca ekleme: anlık görüntüler ilk kez oluşturuldu.
- CI `breaking-guard` işi (`scripts/check_breaking.py`): `tests/compat/snapshots/` altını
  değiştiren bir PR, CHANGELOG `[Unreleased]` bölümüne `KIRICI` içeren bir satır eklemezse düşer.

### Changed
- Eklenti şablonunun iş akışı (`templates/plugin/.github/workflows/ci.yml`) deponun güncel
  sabitlemelerine çekildi: `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0. Dependabot
  şablon dizinini taramadığı için yeni test (`tests/unit/test_workflow_pins.py`) şablon
  sabitlemelerinin depodakilerle aynı olmasını ve her `uses:` satırının SHA + sürüm yorumu
  taşımasını denetler.

### Fixed
- `--json` listeleri eşitlik durumunda da belirlenimci sırada: servisler port, taşıma, host;
  teknolojiler ad, URL, sürüm; tarama geçmişi zaman ve kimlik; workflow çalışmaları zaman ve
  kimlik. Önceden eşit anahtarlarda sıra veritabanına kalıyordu (TUI de aynı sorguları kullanır).
- TUI: kapanırken biten bir worker'ın sonucu artık uygulamayı çökertmiyor. Ekranlar sonucu
  ortak `Pane.deliver` ile uyguluyor; uygulama kapanıyorsa ya da ekran DOM'da değilse sonuç
  bırakılıyor. Önceden ör. öneriler yüklenirken çıkışta `NoMatches '#suggestions'` ile
  çöküyordu. Varlık ekranındaki zaman çizelgesi DOM'u worker iş parçacığında sorguluyordu;
  sorgu ana iş parçacığına taşındı.
- Testler: `settle` süre sınırı artık worker ve animasyon beklemelerini de kapsıyor. Önceden
  takılan bir animasyon beklemesi sınırı aşıyordu (yerelde 970 s). Aşılırsa hangi aşamada
  kalındığı ve animatörün durumu raporlanıyor.
- TUI: sekme etkinleşme iletisi, ekranlar DOM'dan sökülürken (kapanış) gelirse uygulama
  `NoMatches` ile çökmüyor; ileti yok sayılıyor. CI'da Python 3.12'de görüldü.
- Testler: `settle` zaman aşımında yalnızca anlık durumu değil, tur kaydını (beklenen worker'lar,
  worker / animasyon / `pause` süreleri, en yavaş ve son turlar) yazar. CI'daki
  `TUI sessizleşmedi: worker=[] kuyruk={}` iletisi kök neden için bilgi vermiyordu.

### Security (public depo sertleştirmesi)
- GitHub ayarları (depo dışında; `gh api` ile): özel güvenlik açığı bildirimi, secret scanning
  ve push protection, Dependabot uyarıları ve güvenlik güncellemeleri açıldı. `main` ruleset'i:
  PR zorunlu, zorla push ve silme yok, doğrusal geçmiş, zorunlu kontroller `test (3.12)`,
  `test (3.13)`, `integration`, `guide-walk`. Birleştirme yalnızca squash, dal otomatik silinir.
- GitHub Actions eylemleri commit SHA ile sabitlendi (yorumda sürüm); şablonun iş akışı dahil.
- CI `dco` işi: PR'daki her commit'te `Signed-off-by:` (`scripts/check_dco.py`; bot ve
  birleştirme commit'leri muaf).
- `.github/dependabot.yml` (uv ve github-actions, haftalık), `.github/CODEOWNERS`.

### Docs
- `docs/replay.md`: Replay kullanımı, garantiler (kanıt doğrulaması, parser sürümlerinin birlikte
  yaşaması, `ParseContext` için gereken alanlar, karşılaştırma anahtarı) ve `apply` sınırı.
  Plugin rehberine parser sürüm kuralı eklendi.
- Dal 1 sonrası kararlar (2026-12-16) `docs/stability.md` ve Faz 7 planına işlendi: kimlik alanı
  adları ve IP metin sırası olduğu gibi donduruldu; `--json` hata nesnesi v1.x'e kaldı;
  `breaking-guard` zorunlu kontrol olacak (ayar bakımcıda).
- Faz 7 kararları (2026-12-16) kayda geçti: yerel AI v1.1+ (v1.0'da yalnızca ADR taslağı);
  ADR-012 ve ADR-013 **Kabul edildi** (Faz 7 dal 2); ADR-010 ve ADR-011 v1.1'e ertelendi, durumları
  "Önerildi"; `--json` taahhüdü 7 komut; KB "desteklenen parametreler"; PyPI yayını bakımcıda.
  Plan, yol haritası, risk kaydı ve plugin rehberi buna göre güncellendi.
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1 uyarlaması; bildirim iletişimi bakımcıdan
  bekleniyor).
- Issue formları: hata bildirimi, özellik isteği; `config.yml` (boş issue kapalı, güvenlik için
  özel bildirim bağlantısı).
- README: İngilizce özet; "pre-alpha, PyPI'de yok" notu.
- CONTRIBUTING: kabul edilmeyen katkılar (istismar, payload, kalıcılık/C2, atlatma) ve kötüye
  kullanım içeren issue'lar için yanıt politikası.
- `docs/public-readiness.md`: kapanan maddelerin durumu.

## [0.6.0] - 2026-12-15

Faz 6 — Plugin ekosistemi. Yeni araç adaptörleri çekirdeğe dokunmadan ayrı paketler olarak:
[docs/plugin-guide](docs/plugin-guide/README.md), şablon `templates/plugin/`, `orbis.sdk`,
[docs/plugins.md](docs/plugins.md). Uçtan uca kayıt (temiz venv + wheel, rehber, uyumsuz
`plugin_api`, Nuclei ile lab):
[docs/demo.md](docs/demo.md#v060-plugin-ekosistemi-rehber--kendi-pluginin--topluluk-adaptörü--lab);
bitti kontrolü: [docs/plans/faz-6.md](docs/plans/faz-6.md#faz-6-bitti-kontrolü-v060-kanıtla)
(ilk madde **harici doğrulama bekliyor**: [docs/contributor-trial.md](docs/contributor-trial.md));
risk durumu: [docs/risks.md](docs/risks.md).

> **Kırıcı değişiklik:** harici plugin'ler artık **onay verilmeden içe aktarılmaz**
> (`orbis plugin install <dağıtım>`; onay sürüme bağlı); manifestteki `trust:` beyanı yok
> sayılır; uyumsuz `plugin_api` `E2005` (yeni kodlar `E2006`–`E2008`); `orbis plugin list`
> sütunları ve JSON alanları değişti. Ayrıntı aşağıda "Changed — KIRICI".

### Docs (Faz 6 — kapanış)
- README: v0.6.0 durumu, plugin bölümü ve kullanıcı uyarısı; plugin rehberinde aynı uyarı.
- [docs/contributor-trial.md](docs/contributor-trial.md): harici katkıcı denemesi (görev,
  önerilen araç, geri bildirim formu).
- docs/demo.md v0.6.0 kaydı; risk kaydı (R7, R10, R12 ve araştırmadan çıkan R13–R15).

### Bilinen sınırlar (sonraki sürümlere)
- Harici katkıyla doğrulama henüz yapılmadı (16.3 ilk madde "kısmen").
- Plugin'ler hâlâ orbis süreciyle aynı yetkide çalışır; izolasyon ADR-010…013 taslaklarında
  (Önerildi).
- Topluluk adaptörlerinde tek araç sürümü (`verified` değil); Subfinder fixture'ları sentetik.
- orbis ve plugin paketleri PyPI'de yayımlanmadı (kaynaktan kurulum).

### Docs (Faz 6 — izolasyon araştırması)
- [docs/research/plugin-isolation.md](docs/research/plugin-isolation.md): plugin izolasyonu ve
  imzalama raporu (tehdit senaryoları, seçenek karşılaştırması, mimari etkisi, izin modeli,
  tedarik zinciri, öneriler, dürüst sınırlar); denemeler `docs/research/spikes/`.
- ADR taslakları (**Önerildi**, kabul edilmedi): ADR-010 plugin host süreci, ADR-011 plugin
  izinleri, ADR-012 `verified` tedarik zinciri, ADR-013 plugin çıktısının doğrulanması.

### Changed — KIRICI (Faz 6 — plugin API)
- Harici plugin'ler (`orbis.plugins` entry point'leri) artık **onay verilmeden içe
  aktarılmaz**: `orbis plugin install <dağıtım>` ile onaylanır; onay paket sürümüne bağlıdır,
  güncellemeden sonra yeniden istenir. [ADR-009](docs/adr/0009-plugin-trust-model.md)
- Harici plugin manifestindeki `trust:` beyanı yok sayılır; seviye kaynaktan belirlenir.
- Uyumsuz `plugin_api` artık `E2005` (önceden genel `E2003`); yeni kodlar `E2006` (kimlik
  çakışması), `E2007` (yükleme/sözleşme hatası), `E2008` (`plugin install`: paket kurulu değil).
- `orbis plugin list` yeni sütunlar ve JSON alanları (`status`, `plugin_api`, `health`,
  `error_code`, `fix`).

### Added (Faz 6 — plugin API)
- `plugin_api` sürümleme: platformdan bağımsız sabit, desteklenen ve kullanımdan kalkan sürümler.
- Manifest JSON Schema: [docs/schemas/plugin-manifest-v1.json](docs/schemas/plugin-manifest-v1.json).
- `orbis plugin validate|dev|install|revoke`; `doctor` onay bekleyen plugin'leri gösterir.
- Güven seviyeleri kaynaktan (core / verified kaydı / community / local); kullanıcı belgesi:
  [docs/plugins.md](docs/plugins.md).

### Added (Faz 6 — SDK)
- `orbis.sdk`: plugin'ler için kararlı yüzey (`BaseAdapter`, `BaseParser`, veri tipleri, gözlem
  kurucuları, hedef normalleştirme); sürümü `plugin_api` ile bağlı (`SDK_VERSION`).
- `orbis plugin test <dizin> [--update-golden]` ve pytest eklentisi
  (`pytest -p orbis.sdk.pytest_plugin`): 14 sözleşme kuralı (SDK001–SDK014) — saf `build()`,
  shell yok, düşmanca hedef/ham argüman, hedef yeri, coverage, KB, fixture + golden.
- Plugin'ler kendi KB girdilerini getirebilir (`manifest.knowledge`); `plan` açıklamaları bunları
  kullanır.
- Örnek SDK plugin'i: WhatWeb (`tests/fixtures/plugins/orbis-sdk-whatweb`).

### Added (Faz 6 — şablon ve rehber)
- Plugin şablonu `templates/plugin/` (ayrı depo olarak kopyalanır; `rename.py`, sahte araç,
  iki araç sürümünden fixture + golden, CI: sözleşme testleri ve `pip-audit`).
- Plugin rehberi [docs/plugin-guide](docs/plugin-guide/README.md); `verified` kabul kriterleri
  ve başvuru akışı; PR şablonunda güvenlik kontrol listesi; `CONTRIBUTING.md` plugin bölümü.
- `orbis plugin test --verified` ve pytest eklentisinde `--orbis-verified`: uyarılar da
  başarısızlık (ör. tek araç sürümü).
- CI `guide-walk` işi: temiz sanal ortamda yalnızca wheel ile rehberin uçtan uca yürüyüşü.

### Changed (Faz 6 — şablon ve rehber)
- `BaseAdapter` coverage alanı çıktı bayraklarını (`-json`, `--log-json=…`) içermez.

### Security (Faz 6 — nuclei sertleştirme)
- `orbis-nuclei`: `-duc`, `-ni` ve `-ept dns,whois` her profilde zorunlu; profilde/ham
  argümanda geri alınamaz (`-duc=false` dahil). Şablon indirme kaynakları ortam değişkenleriyle
  kapalı. Ad içeren URL'ler IP'ye sabitlenir (nuclei hedef için dış çözücüye sorgu yapmaz);
  `-H`/`-sni` kullanıcıya kapalı (kırıcı: önceden ham argümanla başlık verilebiliyordu).
  `-pt dns|whois` reddedilir.
- `orbis-subfinder`: `-duc` zorunlu ve geri alınamaz; önizleme pasif kaynakların internete
  sorulduğunu söyler.
- Test bekçisi `tests/netguard.py`: araç boş ağ ad alanında çalışır, her dış bağlantı denemesi
  strace ile yakalanır ve testi kırar. Nuclei'nin tek kaçınılmaz denemesi (cdncheck `init()`
  IPv6 yoklaması, veri göndermeyen UDP `connect`) belgelenmiş, dar bir istisnadır.

### Added (Faz 6 — topluluk adaptörleri)
- `plugins/orbis-subfinder`: pasif alt alan adı keşfi; adlar kapsam adayı, taramaya girdi olmaz;
  çözümleme yapan seçenekler yasak.
- `plugins/orbis-nuclei`: şablon tabanlı tarama; risk şablon etiketlerinden (müdahaleci etiket →
  MÜDAHALECİ, test türü `intrusive`, güçlü onay); güncelleme denetimi ve interactsh kapalı;
  şablon indirme/güncelleme ve dış servis bayrakları yasak; eşleşmeler bulgu olur. Lab
  şablonları ve gerçek nuclei 3.11.1 fixture'ları.
- CI: `plugin-isolation` (plugin PR'ı `src/orbis/`'e dokunamaz), entegrasyon işinde nuclei.

### Added (Faz 6 — SDK gözlemleri)
- Pasif kaynaklardan gelen adlar (IP'siz `hostname` gözlemi) envanterde ad olarak oluşur ve
  kapsam kurallarınca tanımlı değilse **aday** kalır (spec 10.5); önceden yok sayılıyordu.
- Aracın doğrudan raporladığı bulgular için `finding` gözlem türü: tür, başlık ve önem derecesi
  araçtan; parmak izi tekrarları birleştirir, `direct` sinyal güveni `firm` yapar.
- `orbis.sdk`: `hostname_observation`, `finding_observation`, `OBS_FINDING`, `SEVERITIES`,
  `SIGNALS` (`plugin_api` 1 içinde geriye uyumlu ekleme).

### Fixed
- Bir plugin'in `SystemExit` yükseltmesi veya entry point taramasının bozulması platformu
  düşürebiliyordu; artık hata yalnızca o plugin'e yazılır.
- Manifestte `tool.executable` için `..` ve `-` ile başlayan adlar kabul ediliyordu.

## [0.5.0] - 2026-12-12

Faz 5 — Raporlama ve TUI. Kullanım: [docs/tui.md](docs/tui.md), [docs/reports.md](docs/reports.md),
[docs/cli.md](docs/cli.md); lab'a karşı gerçek araçlarla, TUI'den yalnızca klavyeyle kayıt:
[docs/demo.md](docs/demo.md#v050-aynı-keşif-tuiden-yalnızca-klavyeyle); bitti kontrolü:
[docs/plans/faz-5.md](docs/plans/faz-5.md#faz-5-bitti-kontrolü-v050-kanıtla); risk durumu:
[docs/risks.md](docs/risks.md).

> **Kırıcı değişiklik:** çıkış kodları spec 6.3'e hizalandı (kullanıcı iptali `4`, araç
> bulunamadı `5`, kullanım hatası `2`, workflow onay bekliyor `6`; ayrıntı aşağıda "Changed —
> KIRICI"). Betiklerinizde `130` veya workflow `5` kontrol ediyorsanız güncelleyin.

### Changed (Faz 5 — kapanış)
- TUI'de kalan tek karar (bekleyen workflow görevlerinin reddi için seçim) core'a taşındı
  (`ActionService.decline_waiting`); TUI'de iş mantığı yok (16.3 kod incelemesi).

### Bilinen sınırlar (sonraki sürümlere)
- Rapor içeriği, `orbis kb param` açıklamaları ve öneri gerekçeleri Türkçe (veri çevirisi).
- `report generate --since` yok; TUI'de `--raw-args` ve `sudo` yok (bilinçli: açık terminal
  etkileşimi gerekir).

### Added (Faz 5 — TUI eylemleri)
- TUI'den tarama (önizleme, onay, MÜDAHALECİ için yazılı güçlü onay, canlı çıktı ve ilerleme,
  iptal), öneri çalıştırma, workflow başlatma/onay/ret/sürdürme/iptal, kapsam kuralı, aday
  kararı, çelişki çözümü, bulgu durumu, rapor ve workspace oluşturma. Uçtan uca akış yalnızca
  klavyeyle. Ayrıntı: [docs/tui.md](docs/tui.md#eylemler).
- `app.actions`: arayüz eylemleri için ince core katmanı (karar mantığı mevcut servislerde).

### Changed
- Yetkili kullanım beyanı işareti `orbis/core/terms.py`'de; CLI ve TUI aynı işareti kullanır.

### Added (Faz 5 — TUI ekranları)
- TUI okuma ekranları: Dashboard, Assets (ağaç, işaretler, ayrıntı, varlık zaman çizelgesi),
  Scans, Workflows, Findings, Reports, Scope (`p`), Settings (`g`). Ayrıntı:
  [docs/tui.md](docs/tui.md).
- `app.views`: arayüz okuma modelleri (TUI depolama katmanına erişmez).

### Fixed
- Kapsam kuralı eklenip kaldırıldığında envanterin kapsam durumları (kapsam içi / aday)
  yeniden hesaplanmıyordu; varlık listesi, rapor ve TUI bir sonraki taramaya kadar eski
  işareti gösteriyordu.
- Tarama önizleme uyarıları (IP sabitleme, sudo, ham argüman, sürüm) İngilizce arayüzde
  Türkçe kalıyordu.

### Added (Faz 5 — TUI iskeleti)
- `orbis tui`: Textual arayüzü. Üst bar (workspace, mod, saat), D/A/S/W/F/R sekmeleri,
  durum çubuğu, `?` yardım ekranı, açık/koyu tema, `NO_COLOR`. Dashboard özet sayıları ve
  canlı olay günlüğünü gösterir. Ayrıntı: [docs/tui.md](docs/tui.md).
- Event Bus artık spec 6.4'ün TUI için gereken olaylarını da yayınlıyor: `scan.progress`,
  `observation.created`, `asset.created`/`asset.updated`, `scope.candidate_found`,
  `workflow.task_state_changed`, `workflow.run_state_changed`, `approval.requested`.
- Bağımlılık: `textual` 8.2 (MIT).

### Changed — KIRICI (Faz 5 — i18n)
- Çıkış kodları spec 6.3'e hizalandı ([docs/cli.md](docs/cli.md#çıkış-kodları)):
  - Kullanıcı iptali artık `4`: Ctrl+C her yerde (önceden `130`), reddedilen onay veya
    onay sorusu (önceden `1`), iptal edilen workflow (önceden `130`).
  - Çalışıp tamamlanmayan tarama `1` (önceden `4`).
  - Araç bulunamadı (`E2001`) `5` (önceden `1`).
  - Geçersiz girdi (`E1xxx`) `2` (önceden `1`).
  - Etkileşimsiz modda onay bekleyen workflow `6` (önceden `5`).

### Added (Faz 5 — i18n)
- Türkçe/İngilizce arayüz (`gettext`): `ORBIS_LANG`, `ui.language`, sistem dili. Yardımlar,
  iletiler, tablolar, hata açıklamaları, `kb error` ve `doctor` çevrildi.
  Ayrıntı: [docs/cli.md](docs/cli.md).
- `--quiet` / `-q` ve `--no-color`.
- Hata kodu bilgi tabanı: her kodun İngilizce karşılığı. Kodun yükselttiği ama KB'de olmayan
  23 hata kodu eklendi.
- `scripts/i18n.py` (çıkar / derle / denetle; ek bağımlılık yok).

### Added (Faz 5 — raporlar)
- Ortak rapor modeli (`ReportModel`): Markdown, HTML ve JSON aynı veriden üretilir; maskeleme ve
  temizleme model sınırında bir kez uygulanır. Markdown çıktısı değişmedi (golden testle bayt
  bayt doğrulandı).
- `report generate --format html`: tek dosya, satır içi CSS, JavaScript yok, sıkı CSP meta
  etiketi, harici kaynak yok, yazdırma stili, renk yanında sembol + metin.
- `report generate --format json`: `schema_version` 1.0, JSON Schema `docs/schemas/report-v1.json`;
  kanıt yolları ve SHA-256 özetleri.
- `report generate --output` (ek kopya, var olan dosya ezilmez — E1017) ve `--diff ESKİ YENİ`.
- [docs/reports.md](docs/reports.md), gerçek lab'dan örnek: [docs/examples/](docs/examples/).

## [0.4.0] - 2026-12-10

Faz 4 — Workflow Engine. Kullanım: [docs/workflows.md](docs/workflows.md); lab'a karşı gerçek
araçlarla kayıt: [docs/demo.md](docs/demo.md#v040-aynı-keşif-bir-workflow-ile); risk durumu:
[docs/risks.md](docs/risks.md).

### Fixed (sürüm demosu)
- Kapsamda port kuralı varken `workflow show`/`run` hedef girdisini adımın port listesi olmadan
  kontrol ediyor, gerçek önizleme izin verse bile reddediyordu (`run` 3 ile çıkardı). Port listesi
  artık girdilerden yerleştirilip kapsam kontrolüne veriliyor; ret satırı nedenini gösteriyor.

### Added (Faz 4 — şablonlar)
- Paketle gelen üç şablon: `web-recon-basic` (Ek D), `quick-inventory`, `dns-recon` (tarama yok).
  `workflow run|show|validate` şablon adı veya dosya yolu alır.
- `orbis workflow list` ve `orbis workflow history`.
- `workflow run --dry-run`: girdilerden belirlenebilen araç adımlarının önizlemesi; çalışma,
  tarama kaydı veya süreç oluşmaz.
- Etkileşimli modda son başarısızlıkta yeniden dene / atla / durdur sorusu (11.6).
- "Tümünü onayla" devam ettirmede hatırlanır; yalnızca hiç başlamamış görevleri kapsar.
- Workflow'dan üretilen raporlar çalışma özetini içerir.
- `docs/workflows.md`.

### Added (Faz 4 — yürütücü)
- Workflow yürütücüsü (spec 11.2–11.8): `needs` sırasıyla DAG, bağımsız dallar paralel,
  `for_each` ile öğe başına görev, bildirimsel `when`, SKIPPED/BLOCKED. Her araç görevi
  `ScanService` üzerinden çalışır (girdi doğrulaması, kapsam kararı, IP sabitleme, önizleme).
- `builtin/select` yalnızca bu çalışmanın taramalarından ve yalnızca kapsam içi varlıkları
  seçer (adaylar hiçbir zaman girdi olmaz); `builtin/report` çalışma raporu yazar.
- Onay kapıları: `auto`/`required`/`by_risk`; her görevin önizlemesi ve kapsam kararı ayrı
  kaydedilir, çalıştırılan argv onaylananla birebir aynı olmak zorunda. MÜDAHALECİ adımlar
  tek tek güçlü onay ister. Etkileşimsiz modda çalışma duraklar (çıkış 5).
- Sınırlar: global eşzamanlı süreç (`workflow.max_parallel`, varsayılan 3; `settings.max_parallel`
  daraltır), host başına 1 aktif tarama.
- Hata politikası: `on_failure: stop|continue`; yalnızca `TIMEOUT` ve adaptörün geçici çıkış
  kodları üstel beklemeyle yeniden denenir; REJECTED/DECLINED asla.
- Devam ettirme: çalışma kilidi, çökme sonrası INTERRUPTED, yetim araç süreç grubunun
  sonlandırılması, yarım görevin onayla yeniden çalışması; tamamlanan görevler tekrar çalışmaz.
- Ctrl+C ve `workflow cancel`: çalışan araçlar süreç gruplarıyla sonlandırılır, çalışma CANCELLED.
- CLI: `orbis workflow run|resume|approve|decline|status|cancel`; `run` önce risk özeti ve onay.
- Göç `0007` (görev verileri). Hata kodu E7020.

### Fixed (Faz 4 — sertleştirme, R5 ve R13)
- Kısmen başarısız olup 0 ile çıkan araçlar artık `complete` coverage üretmez (R5): FFUF'ta
  `Errors: N` > 0 veya 429 → `partial` (429 endpoint sayılmaz; tüm profillerde `-mc` 429
  içerir), Gobuster'da stderr `[ERROR]` → `partial`, httpx/WhatWeb'de yanıt vermeyen hedef →
  `failed`. Lab'a her zaman 429 döndüren `/slow` yolu eklendi.
- Web araçlarında DNS rebinding (R13): ad içeren URL'ler kapsam kontrolünde doğrulanan IP'ye
  sabitlenir, ad `Host` başlığı (FFUF/httpx'te https için `-sni`) olur; sonuçlar ada geri
  çevrilir. Sabitlenemeyen durumlarda süreç başlamadan hemen önce kapsam ve DNS yeniden
  kontrol edilir; yanıt değiştiyse tarama başlamaz.

### Added (Faz 4 — çalışma durumu)
- Workflow çalışma ve görev tabloları (göç `0006`; kısa kimlik `R-0001`).
- Görev ve çalışma durum makineleri (spec 11.6, 11.7); geçersiz geçiş E7018. Spec'e iki
  netleştirme: `REJECTED` ayrı bir son durumdur (kapsam reddi yeniden denenmez);
  `INTERRUPTED` yalnızca onaya (`AWAITING_APPROVAL`) döner.
- Çalışma deposu: workflow dosyasının bayt bayt kopyası ve SHA-256'sı (değiştirilmiş kopya
  E7019); her geçiş doğrulanır, deneme sayılır ve denetlenir; `state.json` aynası atomik yazılır
  ve yazılamazsa geçiş geri alınır; çökme sonrası `RUNNING` görevler `INTERRUPTED` olur.

### Added (Faz 4 — ifadeler)
- Değişken yerleştirme (spec 11.4): elle yazılmış, tek geçişli şablon ayrıştırıcısı; yükleme
  anındaki kontrol ile çalışma anı aynı dilbilgisini kullanır. Yalnızca `${inputs.x}`,
  `${item.x}`, `${steps.id.x}`; Jinja sınırlayıcıları ve kabuk ikamesi (`$(`, ters tırnak)
  reddedilir. Yerleştirilen değer yeniden yorumlanmaz; eksik/boş/yapısal değer hatadır (E7017).
- `when: {step, status, has_results}` bildirimsel koşulu.
- Adım → `ScanRequest`: CLI ile birebir aynı biçim; `ScanService.prepare` aynı doğrulamaları
  (girdi, profil, kapsam, IP sabitleme) uygular. Kapsam dışı veya enjekte edilmiş değer CLI ile
  aynı hatayla reddedilir.
- T7 güvenlik testleri ve Hypothesis özellik testleri.
- Filtrelerde `regex` operatörü bilinçli olarak yok (Python `re` ReDoS'a açık); açık bir
  hata mesajıyla reddedilir.

### Added (Faz 4 — workflow şeması)
- Workflow tanım şeması (spec 11.3, Ek D): katı Pydantic modelleri; bilinmeyen alan hatadır.
  Yeniden deneme yalnızca geçici nedenlerde (`TIMEOUT`, `TRANSIENT_EXIT`, `NETWORK`); kapsam
  reddi, kullanıcı reddi ve doğrulama hataları reddedilir.
- Güvenli yükleme (T7): YAML takma adları, açık etiketler (`!!python/…`), 16 düzeyi aşan iç
  içe yapı ve 256 KiB üstü dosyalar reddedilir. `on/off/yes/no` bool sayılmaz (spec'in kendi
  `retry: {on: [TIMEOUT]}` örneği aksi hâlde bozuluyordu).
- Statik doğrulama, tüm sorunlar birlikte: `needs` ve döngü (döngü adım adım adlandırılır),
  adaptör/builtin varlığı, manifest `consumes`/`produces` ile tip uyumu, `${…}` başvuruları
  (yalnızca `inputs.x`, `item.x`, `steps.id.x`), `builtin/select` ve `builtin/report`
  seçenekleri, profil, timeout üst sınırı, `approval: auto` kısıtı, `min_platform`.
- `orbis workflow validate|show <dosya> [--input ad=değer]`: çalıştırmadan önceki özet (adımlar,
  en yüksek risk, gerekli test türleri, onay gerektiren adımlar, girdilerin kapsam kontrolü).
  Hiçbir şey çalıştırmaz; kapsam kararları denetim günlüğüne yazılmaz. Hata kodları E7010–E7016.

## [0.3.0] - 2026-12-07

Faz 3 — Workspace Intelligence. Kapanış kontrolü ve gerçek araçlarla demo:
[docs/demo.md](docs/demo.md); risk durumu: [docs/risks.md](docs/risks.md).

### Added (Faz 3 — kapanış)
- Raporda "Değişiklikler" bölümü (Ek E §4) ve özet satırı; UNCHANGED satırlar gösterilmez.
- Rapor tablolarında son çalışmada `REMOVED`/`UNVERIFIED` olan satırlar "⚠ son çalışmada …"
  ile işaretlenir.
- `report generate --format markdown` (`md` takma adı).
- `docs/demo.md` (lab'a karşı gerçek Nmap/WhatWeb/FFUF ile uçtan uca kayıt), `docs/risks.md`.

### Changed
- `orbis diff --last 2` artık son iki *taramayı* değil, her (araç, hedef kümesi) için en son
  tarama ile bir öncekini karşılaştırır; profil farklı olabilir.

### Fixed
- Rapordaki ve `findings show` içindeki komutlar `$HOME` altındaki yolları (ör. wordlist)
  olduğu gibi gösteriyor, kullanıcı adını sızdırıyordu; artık `~/…` (tırnak dışında).

### Added (Faz 3 — bulgular)
- Finding modeli ve durum geçmişi (göç `0005`, yükseltme öncesi otomatik yedek).
- Bulgular gözlemlerden düzenlenebilir `rules/findings.yaml` ile türetilir (mevcut araçların
  hiçbiri doğrudan bulgu raporlamaz). Başlık, tür ve önem derecesi kural dosyasındadır;
  gelen kurallar `info` varsayılanlıdır: yönetim paneli, sürüm kontrol meta verisi, yedek
  yolu, yapılandırma dosyası, dizin listeleme, sunucu sürümü açıklama.
- Parmak izi `sha256(tür | kanonik konum | kural)` (spec 8.5): aynı parmak izi tek kayıt; ilk
  gözlem `creates`, sonrakiler `supports`, `last_seen` ilerler. Güven: tek araç dolaylı
  `tentative`, doğrudan işaret veya iki bağımsız araç `firm`, kullanıcı doğrulaması `confirmed`.
- `orbis findings list/show/status`: durum makinesi (spec 7.6), her değişiklik kim/ne zaman/not
  ile kaydedilir ve denetlenir; `false_positive`/`accepted_risk` için not zorunlu. Taramalar
  durumu değiştirmez; `resolved` sonrası yeniden görülen bulgu `show` içinde işaretlenir.
- Rapor: "Bulgular" bölümü (kanıt dosyası, konum, komut) ve önem derecesine göre özet;
  `assets show` bulguları endpoint/servis altında gösterir.

### Added (Faz 3 — korelasyon ve çelişkiler)
- Çelişki işaretleme (spec 8.4): servis durum/ürün/sürüm ve teknoloji sürümü için her aracın
  en son iddiası karşılaştırılır; farklıysa nitelik `conflicts` listesine girer. Gösterilen değer
  düzenlenebilir `rules/source_reliability.yaml` tablosuna göre seçilir, diğerleri alternatif
  gözlem olarak kalır. Sürümler yalnızca aynı ürünü raporlayan kaynaklar arasında karşılaştırılır.
- `orbis assets resolve <ip:tcp/port> --attr product --value nginx [--note]` / `--clear`:
  yalnızca gözlenmiş değerler seçilebilir; çelişki işareti görünür kalır; denetim günlüğüne yazılır.
- `orbis assets merge <kanonik> <takma-ad>` / `unmerge` (spec 8.3): iki IP'yi veya iki adı aynı
  varlık olarak bağlar (göç `0004`); zincir ve kendine birleştirme reddedilir, kapsam durumu her
  kayıtta ayrı kalır (birleştirme kapsamı genişletmez), işlemler denetlenir.
- `assets show`, `assets list` (JSON dahil) ve Markdown rapor çelişkileri, öncelik nedenini,
  alternatifleri ve birleştirmeleri gösterir.

### Changed
- Kapalı/filtreli Nmap sonuçları artık var olan servise kanıt olarak bağlanır; durum en son
  doğrudan port sondasından gelir ve bir HTTP yanıtıyla çelişirse işaretlenir.
- `capture-fixtures` iş akışı yalnızca elle (`workflow_dispatch`) çalışır.

### Added (Faz 3 — DNS ve hostname)
- Hostname ve HostnameResolution modelleri (göç `0003`, yükseltme öncesi otomatik yedek korunur).
- DNSx adaptörü (`dnsx_jsonl@1` parser'ı): gerçek lab çıktısıyla fixture'lar (normal, wildcard,
  NXDOMAIN, boş, kısmi), `dns_resolve` coverage, wildcard DNS tespiti (sonda adı) ve işaretleme.
- Seviye 2 korelasyon: DNS, Nmap (PTR) ve httpx gözlemleri Hostname'i Host'a bağlar; birleştirme
  değil bağlama, kaynaklar `EntityObservation` ile korunur.
- DNS farkında kapsam (`scope/resolver.py`): `dns.resolver` yapılandırmasıyla belirli bir çözücü
  (dnspython; sistem çözücüsüne dokunmaz), CNAME zincirinin sonu kapsam dışıysa uyarı.
- Aday akışı: keşfedilen kapsam dışı ad/IP `candidate`; `orbis scope candidates` (liste),
  `accept` (include kuralı), `reject` (exclude kuralı). Wildcard altındaki adlar listeye toplu düşmez.
- Manifest alanı `contacts_target`: yalnızca çözücüye sorgu gönderen araçlar (DNSx) için port
  kuralları ve çözümlenen IP kontrolü uygulanmaz; ad kuralları ve hariç tutmalar aynen geçerli.
- Lab'a CoreDNS (`coredns/coredns:1.12.1`, yalnızca `127.0.0.1:15353`, forward yok) ve gerçek
  fixture'ları CI'da yakalayan `capture-fixtures` iş akışı; `docs/third-party.md`.

### Fixed
- httpx her çalıştırmada GitHub'a güncelleme kontrolü yapıyordu; artık `-duc` ile kapalı.
- İçe aktarılan hostların kapsam durumu, kapsamda port kuralı varken yanlışlıkla `candidate`
  oluyordu; durum artık port kurallarından bağımsız (`target_status`) hesaplanır.


### Added (Faz 3 — coverage ve diff)
- Kapsam farkında Scan Diff Engine (spec bölüm 9): `NEW`, `NEW_FIRST_COVERAGE`, `CHANGED`,
  `REMOVED`, `UNVERIFIED`, `UNCHANGED`. Bir varlık yalnızca yeni çalışma onu `complete` olarak
  kapsadıysa `REMOVED` sayılır; dar port aralığı, farklı wordlist, zaman aşımı veya erişilemeyen
  host `UNVERIFIED` üretir. Gürültü (Nmap `extra`, ±%10 içerik boyutu) değişiklik sayılmaz.
- `orbis diff <eski> <yeni>` (virgülle birden çok tarama), `--last 2 --tool <araç>`,
  `--type`, `--changes-only`, `--json`.
- Nmap coverage'ı XML `scaninfo`'daki gerçek port listesinden, host bazında; yanıt vermeyen IP
  hedefleri `failed`, her hedef için `host_discovery`. İçe aktarılan taramalar da aynı kuralları kullanır.

### Changed
- Coverage sonucu yürütme durumunu da dikkate alır: zaman aşımı/iptal edilen taramalar `partial`
  (önceden ayrıştırma başarılıysa `complete` sayılabiliyordu).
- WhatWeb coverage check adı spec ile uyumlu: `technology` → `web_tech` (alan `aggression:N`).

## [0.2.0] - 2026-12-06

İlk etiketli sürüm. v0.1.0 etiketlenmediği için bu sürüm Faz 0, Faz 1 ve Faz 2'nin tamamını içerir.
PyPI yayını henüz yapılmadı.

### Changed (yeniden adlandırma)
- Proje adı eski çalışma adı `aracim`'den `orbis`'e değişti: Python paketi `orbis`, CLI komutu
  `orbis`, plugin entry point grubu `orbis.plugins`, ortam değişkenleri `ORBIS_*`, veri/yapılandırma
  dizinleri `~/.local/share/orbis` ve `~/.config/orbis`. PyPI dağıtım adı `orbis-recon`
  (`orbis` adı PyPI'de dolu). Yayımlanmış sürüm olmadığı için eski ad için uyumluluk katmanı yok.

### Added (Faz 2 — çoklu araç)
- FFUF (`ffuf_json@1`), WhatWeb (`whatweb_json@1`), httpx/ProjectDiscovery (`httpx_jsonl@1`)
  ve Gobuster (`gobuster_text@1`, text-fallback) adaptörleri ve parser'ları; fixture + golden testleri.
- Ortak manifest tabanlı adaptör sınıfı; manifest alanları: `target_kinds`, `max_targets`,
  `requires_wordlist`, `forbidden_raw_flags`, `raw_flag_style`, `structured_output`.
- Plugin registry: `orbis.plugins` entry point keşfi, manifest/sözleşme doğrulama, güven
  seviyesi düşürme (harici plugin `core` olamaz), `orbis plugin list`.
- `orbis doctor`: OK/WARN/MISS/FAIL; yanlış program tespiti (Python `httpx` ≠ ProjectDiscovery),
  sürüm, text-fallback, wordlist ve ham soket yetkisi kontrolleri.
- Endpoint ve Technology modelleri (göç `0002`), Service.tunnel; HTTP yanıtlarından servis bağlama.
- Teknoloji adı normalizasyonu (`Apache httpd` / `apache2` → `apache-httpd`).
- Sonraki adım öneri motoru (workflow v1): bildirimsel kurallar (`rules/suggestions.yaml`),
  `eval`'siz filtre dili, kapsam/coverage/araç sağlığı farkında; `orbis suggest [run N]`.
- Markdown rapor: kanıt dosyası + konum + komut referansı, kaçışlama ve maskeleme;
  `orbis report generate`.
- `orbis import nmap`: içe aktarılan taramalar `origin=import`, coverage scaninfo'dan,
  kapsam dışı hostlar `candidate`.
- Kullanıcı yapılandırması (`config.toml`, `ORBIS_*`): wordlist'ler, araç ikili adları;
  gizli anahtarlar reddedilir. SecLists otomatik tespiti.
- CLI: `scan web`, `scan run`, global `--json`, Beginner/Advanced moduna göre açıklamalar.
- Laboratuvar ortamı (`lab/`, docker-compose, yalnızca 127.0.0.1) ve entegrasyon testleri.

### Fixed (Faz 2)
- Python 3.12'de lider süreç bitip bir alt süreç pipe'ları açık tuttuğunda tamamlanan taramalar
  TIMEOUT olarak kaydediliyordu; lider çıkışı artık `returncode` ile izleniyor.
- WhatWeb: `Vulnerable-To-XSS` gibi zafiyet sezgileri ve güvenlik başlığı eklentileri teknoloji
  olarak kaydediliyordu; teknoloji sürüm alanı artık yalnızca sürüme benzeyen değerleri kabul ediyor
  (hedefin kontrolündeki metin saklanmıyor). Gerçek WhatWeb 0.6.4 lab çıktısıyla bulundu.
- Kapsam: URL hedeflerinde port kuralları URL'nin portuyla değerlendiriliyor; önceden port kuralı
  olan kapsamlarda web taramaları ve öneriler reddediliyordu. Lab entegrasyon testiyle bulundu.

### Changed (Faz 2)
- Parser fixture'ları gerçek lab çıktılarıyla değiştirildi (normal, boş, kısmi; sürüm ve komut
  satırı `.meta.yaml` içinde); elle hazırlananlar `tests/fixtures/synthetic/` altında.
- Entegrasyon testleri yalnızca lab ortamına karşı çalışır ve varsayılan çalıştırmada yoktur.
- Ham argüman doğrulamasında kısa bayrak önek eşleşmesi araç başına (`raw_flag_style`);
  Go araçlarının tek tireli uzun bayrakları (`-rate`) artık yanlışlıkla engellenmez.

### Added (Faz 0–1 — çekirdek)
- Depo iskeleti: pyproject, Ruff (ADR-003 banned-api), Mypy strict, pytest, GitHub Actions.
- ADR-001 … ADR-007.
- Normalizasyon (IP, CIDR, hostname/IDN, port, URL) + Hypothesis testleri.
- Scope Manager: ip/cidr/domain/wildcard/url/port kuralları, exclude önceliği, test türleri,
  geçerlilik penceresi, DNS çözümleme kontrolü, geniş CIDR onayı, `scope.yaml`.
- Execution Engine: shell'siz yürütme, süreç grubu, timeout, iptal, çıktı sınırı, durum makinesi.
- Nmap adaptörü (fast/standard/deep/custom) ve `nmap_xml@1` parser'ı.
- Command Preview & Explain, Knowledge Base (nmap parametreleri, hata kodları).
- SQLite (WAL) depolama: Scan, Evidence, Observation, Coverage, Host, Service, EntityObservation.
- CLI: `init`, `workspace`, `scope`, `scan services`, `history`, `assets`, `kb`, `doctor`.
- Denetim kaydı, maskeleme, terminal çıktısı temizleme.
- Alembic göçleri (`0001`) ve göç öncesi otomatik veritabanı yedeği.
- `scan services --sudo`: root gerektiren parametrelerde yalnızca araç sürecinin tek seferlik
  yükseltilmesi (`sudo -n -- <mutlak yol>`), önizlemede açıkça gösterilir, `--yes` ile atlanamaz.
- Test kapsamı ölçümü ve modül grubu eşikleri (`scripts/coverage_gate.py`), CI'da `pip-audit`.
- `uv.lock`.

### Fixed (Faz 1)
- Süreç pipe transport'ları GC'ye bırakılmadan kapatılıyor (fd sızıntısı).

[Unreleased]: https://github.com/Serhat-92/orbis/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Serhat-92/orbis/releases/tag/v1.0.0
[0.6.0]: https://github.com/Serhat-92/orbis/releases/tag/v0.6.0
[0.5.0]: https://github.com/Serhat-92/orbis/releases/tag/v0.5.0
[0.4.0]: https://github.com/Serhat-92/orbis/releases/tag/v0.4.0
[0.3.0]: https://github.com/Serhat-92/orbis/releases/tag/v0.3.0
[0.2.0]: https://github.com/Serhat-92/orbis/releases/tag/v0.2.0
