# Plugin izolasyonu ve imzalama — araştırma raporu (Faz 6, dal 5)

- **Durum:** Araştırma raporu. Karar değildir; önerilen kararlar `docs/adr/0010`–`0013`
  taslaklarındadır (**Önerildi**).
- **Tarih:** 2026-12-13
- **Kapsam:** Proje tanıtımı v2.0 §6.5 ("Önemli kısıt"), §13.2 T5 ve T12, §18.4–18.5; ADR-003,
  ADR-008, ADR-009.
- **Yöntem:** Resmi dokümantasyon, PEP'ler ve proje depoları (kaynaklar en sonda); `docs/research/spikes/` altında 4 küçük deneme. Denemelerin hepsi yerel makinede, boş bir ağ ad alanında (`unshare -rn`) çalıştı; lab dışına (ya da lab'a) hiçbir ağ trafiği üretilmedi.

---

## Özet

1. **Bugün:** onaylanan bir plugin, orbis süreciyle aynı süreçte ve aynı kullanıcı yetkisiyle
   çalışır. ADR-009 onaysız kodun içe aktarılmasını engelliyor, ama onaydan sonra güvenlik
   sınırı yoktur.
2. **En önemli orbis'e özgü risk:** kötü niyetli bir plugin yalnızca dosya çalmakla kalmaz.
   **Kapsam denetimini atlatarak** kullanıcıya yetkisiz bir hedefi taratabilir. Bu, yasal sonucu
   olan bir senaryo.
3. **Python düzeyinde kısıtlama işe yaramaz.** Denetim kancaları (PEP 578) tasarım gereği
   sandbox değildir; deneme 1'de `ctypes` ile 3 satırda atlatıldı. Gerçek sınır **işletim
   sistemi** düzeyinde olmalıdır.
4. **Mimari zaten elverişli:** `build()` saf, parser yalnızca bir dosya okuyor, yürütme tek
   kapıda (ADR-003). Plugin'i ayrı bir süreçte, dar bir JSON-RPC protokolüyle çalıştırmak
   ucuz: kalıcı süreçte çağrı başına ~0,06 ms (deneme 4). Linux'ta bu süreç Landlock ve ağ ad
   alanıyla yetkisiz biçimde kısıtlanabiliyor (deneme 2 ve 3).
5. **İlk öneri (v0.6/v0.7):**
   - çekirdek, plugin çıktısını **güvenilmez veri** olarak yeniden doğrulasın;
   - `verified` kaydı **dosya özetleriyle** sabitlensin;
   - ardından plugin'ler ayrı bir "plugin host" sürecine taşınsın ve Linux'ta Landlock + ağsız ad
     alanıyla kısıtlansın.

   macOS ve Windows'ta yalnızca süreç ayrımı mümkün; bu açıkça "kısıtlanmamış" diye gösterilmeli.
6. **Dürüst sınır:** hiçbir seçenek "community plugin'e güvenmek" ihtiyacını ortadan
   kaldırmaz. İzole bir plugin bile **yanlış sonuç** üretebilir (bulgu gizleme, sahte bulgu).
   İzolasyon sızdırmayı ve sistem üzerindeki etkiyi sınırlar; sonuçların doğruluğunu
   sağlamaz.

---

## 1. Mevcut durum ve gerçekçi saldırı senaryoları

### Ne var

- **Keşif:** plugin'ler `orbis.plugins` entry point'iyle bulunur. `verified` ve `community` kod
  **onaylanmadan içe aktarılmaz** (ADR-009); onay dağıtım adı ve sürümüne bağlıdır.
- **Onaydan sonra:** plugin modülü orbis'in Python sürecinde çalışır. `build()`, `explain()`,
  `coverage()` ve parser'ın `parse()` çağrıları doğrudan fonksiyon çağrısıdır. Plugin'in
  erişebildiği her şeye orbis de erişir:
  - kullanıcının ev dizini (`~/.ssh`, tarayıcı profilleri, bulut kimlik bilgileri);
  - workspace veritabanı (bulgular, kapsam, kanıtlar: müşteri verisi);
  - ağ;
  - alt süreç başlatma (`subprocess`; ADR-003 yalnızca lint kuralıyla korunuyor, çalışma
    zamanında değil).
- **Sözleşme testleri (SDK001–SDK014)** dürüst plugin'in hatalarını yakalar (saf `build()`,
  shell yok, düşmanca hedef …). Kötü niyetli koda karşı koruma **değildir**: denetim yalnızca
  `orbis plugin test` sırasında yapılır, kod çalışma anında farklı davranabilir.

### Senaryolar (T5: kötü niyetli plugin; T12: tedarik zinciri)

| # | Senaryo | Nasıl | Etki | Olasılık |
|---|---|---|---|---|
| S1 | Kimlik bilgisi/dosya hırsızlığı | `import` sırasında (onaydan hemen sonra) `~/.ssh`, `~/.aws`, tarayıcı çerezleri okunur, ağdan gönderilir | Yüksek: kullanıcının tüm hesapları | Düşük–orta (community plugin sayısı az; PyPI'de kötü amaçlı paket rutin bir olgu: PyPI 2025'te 2000+ kötü amaçlı paket raporu işledi) |
| S2 | **Kapsam atlatma** | Plugin `ScopeEvaluator`'ı veya `CommandSpec`'i çalışma anında değiştirir (monkeypatch); onay ekranı başka argv, çalışan süreç başka argv | **Çok yüksek ve orbis'e özgü**: kullanıcı yetkisiz bir sisteme saldırmış olur (yasal sorumluluk). orbis'in tüm güvencesi (§10) delinir | Düşük (hedefli saldırı gerekir), ama etkisi nedeniyle öncelikli |
| S3 | Müşteri verisi sızıntısı | Workspace SQLite'ı ve kanıt dosyaları okunur | Yüksek (gizlilik/sözleşme ihlali) | Düşük–orta |
| S4 | Sonuç manipülasyonu | Parser bulguları gizler ya da sahte bulgu üretir | Orta (yanlış güven duygusu) | Düşük; **izolasyon bunu engellemez** |
| S5 | Kalıcılık | `~/.bashrc`, `~/.config/autostart`, başka bir paketin dosyaları değiştirilir | Yüksek | Düşük |
| S6 | Ele geçirilmiş bağımlılık (T12) | Plugin'in ya da orbis'in bir bağımlılığının yeni sürümü kötü kod içerir; plugin sürümü değişmediği için **yeniden onay istenmez** | S1–S5 ile aynı | Orta: hesap ele geçirme/oltalama (PyPI 2025 olay raporu), popüler paketlere tedarik zinciri saldırısı (PyPI 2026 litellm/telnyx olay raporu) |
| S7 | Yazım hatası/taklit paket | `orbis-nucleii` gibi bir ad | S1 ile aynı | Düşük (orbis onay ekranı dağıtım adını gösterir) |

**Not:** S6 bugünkü onay modelinin açığıdır. Onay `orbis-nuclei==0.1.0`'a bağlı, ama bu
paketin bağımlılık ağacına bağlı değil.

---

## 2. İzolasyon seçenekleri

### 2.1 Python düzeyinde kısıtlama: yetersiz

- **Denetim kancaları (PEP 578):**
  - PEP'in kendisi bunun bir sandbox olmadığını söylüyor.
  - Tasarım bir *deny-list*'tir ve her yolu kapatamaz.
  - CPython hata kayıtlarında kanca listesine erişip onu temizleme yolu da bildirilmiş.
  - **Deneme 1:** `open` olayını reddeden kanca, aynı dosyanın `ctypes` ile libc
    `open/read` çağrılarıyla okunmasını durdurmadı.
- **`RestrictedPython` ve benzerleri:** plugin'lerin normal Python kütüphanelerini (yaml, json,
  regex) kullanmasını engeller ve yine de C uzantıları, `ctypes` ya da nesne grafiği üzerinden
  kaçışlara açıktır.
- **Sonuç:** Python içinden Python'u kısıtlamak bir güvenlik sınırı **değildir**. Yalnızca
  dürüst hataları erken yakalamak için kullanılabilir; sözleşme testleri bunu zaten yapıyor.

### 2.2 Ayrı alt süreç + dar IPC (JSON-RPC 2.0)

Plugin kodu ayrı bir "plugin host" sürecinde çalışır. Çekirdek bu süreçle satır başına bir JSON
mesajıyla konuşur; metotlar `build`, `explain`, `coverage`, `parse`, `describe`.

- **Engeller:**
  - Plugin'in orbis süreç belleğine erişimini engeller: `ScopeEvaluator`'ı, `CommandSpec`'i
    ya da veritabanı oturumunu monkeypatch edemez. **S2'nin çalışma zamanı biçimi kapanır**,
    çünkü çekirdek argv'yi yalnızca kendi doğrulamasından sonra çalıştırır.
  - Plugin çökmeleri ve sonsuz döngüler zaman aşımıyla öldürülür.
- **Engelleyemez (tek başına):** aynı kullanıcı kimliğiyle çalıştığı için dosya okuma (S1, S3),
  ağ ve kalıcılık (S5) **açık kalır**. İşletim sistemi kısıtlamasıyla birleştirilmelidir.
- **Maliyet (deneme 4):**

  | Yöntem | Süre |
  |---|---|
  | Süreç içi `build()` | 0,025 ms |
  | Her çağrıda yeni süreç | ~166 ms (Python başlatma ve orbis içe aktarma; ayrıca ölçülmedi) |
  | Kalıcı süreç | **~0,06 ms/çağrı** |

  Tarama başına birkaç çağrı yapıldığı için performans engel değil.
- **Taşınabilirlik:** her işletim sistemi.
- **Geliştirici deneyimi:** SDK sınırı zaten bu biçimde. `BaseAdapter`/`BaseParser` host
  içinde çalışır; plugin yazarı farkı görmez.
- **Hata ayıklama:** `orbis plugin dev` için bir "süreç içi" geliştirici modu kalabilir; böyle
  çalışırken açıkça işaretlenir.

### 2.3 Linux: Landlock, ağ ad alanı, seccomp, bubblewrap

| Yöntem | Engeller | Engelleyemez / koşul |
|---|---|---|
| **Landlock** (yetkisiz; dosya erişimi 5.13+, TCP bind/connect ABI 4 = 6.7+) | Plugin host'un izin verilmeyen dizinleri okumasını ve yazmasını (S1, S3, S5), izinsiz TCP bağlantılarını | UDP (yeni ABI'lerde ekleniyor, çekirdeğe bağlı); CPU/bellek tüketimi; eski çekirdeklerde "en iyi çaba" (ABI düşükse kural düşürülür). **Deneme 2:** ev dizinindeki anahtar `EACCES`, 127.0.0.1 TCP `EACCES`, çalışma dizinine yazma serbest (ABI 7) |
| **Ağ ad alanı** (`unshare -rn`, bwrap `--unshare-net`) | **Tüm** ağ çıkışını (UDP/DNS sızdırma dahil): ad alanında yalnızca `lo` var | Yetkisiz kullanıcı ad alanı gerekir; Ubuntu 24.04+ AppArmor bunu varsayılan olarak kısıtlar, bwrap ise bir profille izinli. `faz-6/nuclei-hardening` dalında CI için `sysctl` ile açıldı |
| **seccomp-bpf** | `execve`, `ptrace`, `socket` gibi sistem çağrılarını tamamen engelleme; çekirdek saldırı yüzeyini küçültme | Yol bazlı kural yazamaz (argüman işaretçilerini göremez); mimariye özgü hata riski (çekirdek belgesi bunu "en büyük tuzak" diye anar); bakım yükü |
| **bubblewrap** | Dosya sistemi görünümü (yalnızca bağlananlar görünür), ağ, PID ve IPC ad alanları tek komutla. **Deneme 3:** ev dizini yok, ağ ulaşılamaz | Ek ikili dosya (`bwrap`) gerekir; kendisi bir politika değil, "sandbox kurma aracı" |

**Öneri:** Landlock (ek bağımlılık yok, yetkisiz, ctypes ile ~80 satır) + ağ ad alanı
(kullanılabiliyorsa). bubblewrap kuruluysa tercih edilen yol; seccomp yalnızca `execve`'yi
yasaklamak için.

### 2.4 macOS ve Windows

- **macOS:**
  - `sandbox-exec` kılavuz sayfasında "DEPRECATED" yazıyor; profil dili (SBPL) Apple
    tarafından üçüncü taraflar için belgelenmemiş.
  - App Sandbox uygulama paketleri içindir; bir CLI alt sürecine uygun değil.
  - Bazı projeler (ör. Bazel) hâlâ `sandbox-exec` kullanıyor, ama desteklenen bir API değil.
- **Windows:**
  - AppContainer gerçek bir güvenlik sınırıdır (dosya ve ağ yetenekleri).
  - Ancak Win32 API ile kurulması ve Python'dan kullanılması zahmetli; yazılı bir rehberi yok.
  - Job Objects yalnızca kaynak sınırı verir (CPU, bellek, süreç sayısı).
- **Sonuç:** iki platformda da makul maliyetle yalnızca **süreç ayrımı (2.2)** ve kaynak
  sınırları mümkün. orbis bu durumu `orbis plugin list` ve önizlemede "kısıtlanmamış" diye
  açıkça göstermeli.

### 2.5 Kapsayıcı (Docker/Podman)

- **Engeller:** dosya sistemi, ağ (özel ağ ya da `none`), kaynak sınırları. Linux dışında da
  (Docker Desktop) çalışır.
- **Engelleyemez / maliyet:**
  - Plugin başına imaj ya da ortak bir imaj gerekir; Python ortamı iki kez yönetilir.
  - Docker daemon'u genelde root yetkisinde ve `docker` grubu root eşdeğeridir; Podman
    rootless daha iyidir.
  - Başlatma süresi saniyeler mertebesinde.
  - Taranan **araçların** (nmap vb.) kapsayıcıda çalışması ağ davranışını değiştirir (NAT,
    ham soket).
- **Sonuç:** "paranoyak mod" olarak isteğe bağlı bir arka uç olabilir; varsayılan olmamalı.

### 2.6 Karşılaştırma

| Seçenek | Güvenlik kazancı | Karmaşıklık | Linux / macOS / Windows | Performans | Geliştirici deneyimi |
|---|---|---|---|---|---|
| Python düzeyi (kancalar, RestrictedPython) | Yok (atlatılır) | Düşük | ✔ / ✔ / ✔ | İyi | Kötü (kütüphaneler bozulur) |
| Ayrı süreç + JSON-RPC | Orta: S2 (çalışma zamanı), çökme izolasyonu | Orta | ✔ / ✔ / ✔ | İyi (kalıcı süreç) | Aynı (SDK gizler) |
| + Landlock + ağ ad alanı | **Yüksek**: S1, S3, S5, ağ sızdırma | Orta | ✔ (çekirdek ≥ 6.7 tam) / ✘ / ✘ | İyi | Aynı; izin bildirimi gerekir |
| + bubblewrap | Yüksek (dosya görünümü + tüm ad alanları) | Orta (ek ikili) | ✔ / ✘ / ✘ | İyi | Aynı |
| Kapsayıcı | Yüksek | Yüksek | ✔ / ~ / ~ | Kötü (saniyeler) | Kötü |
| macOS `sandbox-exec` | Orta–yüksek | Yüksek (belgesiz) | ✘ / ~ / ✘ | İyi | Kırılgan |
| Windows AppContainer | Yüksek | Çok yüksek | ✘ / ✘ / ~ | İyi | Kırılgan |

---

## 3. Mimari etkisi

### Plugin neleri bilmeli?

- **`build()`:** `ScanRequest` (hedefler, profil, seçenekler, ham argümanlar), manifest,
  çalışma dizininin **yolu** (string; dosya erişimi değil) ve KB dosyaları (paketin kendi
  dizini, salt okunur). Ağ, alt süreç ve ev dizini gerekmez. Bunu zaten SDK005 doğruluyor.
- **`explain()`:** argv ve KB (kendi paket dizini).
- **`coverage()`:** `CommandSpec`.
- **`assess_coverage`:** henüz SDK'da değil; ham çıktıyı okuduğu için parser gibi ele alınmalı.

Yani plugin host'un ihtiyacı yalnızca kendi paket dizinini (ve Python'u) okumaktır.

### Parser'lar izole sürece taşınabilir mi?

Evet, ve en temiz aday bunlardır.

- **Girdi:** ham çıktı dosyası. Ya yalnızca o dosyaya salt okunur Landlock izni verilir ya da
  içerik/fd IPC ile geçirilir. Ayrıca `ParseContext` (tarama kimliği, hedef ipucu) gerekir.
- **Çıktı:** gözlemlerin JSON listesi.
- **Ağ ve yazma:** gerekmez.
- **Çekirdek doğrulaması:** gözlem türü bilinen kümede mi, nitelik şemaları, boyut ve sayı
  sınırları (T3), metin alanları için kaçış (T8, zaten var).

### ADR-003 ("tek yürütme kapısı") ve ScopeDecision

İzolasyon bu ilkeleri **güçlendirir**, çünkü bugün yalnızca lint kuralıyla korunuyorlar.

1. **Plugin host süreç başlatamaz.** Bu seccomp (`execve` yasak) ya da Landlock (`EXECUTE`
   hakkı yalnızca Python'a) ile sağlanır. Yürütme yalnızca çekirdeğin `orbis.execution` kapısından
   geçer.
2. **`CommandSpec` güvenilmez veridir.** Çekirdek plugin'den gelen her alanı yeniden doğrular;
   bu adım izolasyondan bağımsız olarak **hemen** yapılabilir:
   - `argv[0]`, manifestteki `tool.executable` (ya da kullanıcı ayarı) olmalı; çekirdek
     kendisi çözer.
   - `targets`, kapsam kararı verilen hedeflerin alt kümesi olmalı; argv'de yalnızca `--`
     sonrasında ya da `target_flag` değeri olarak görünmeli (SDK009'un çalışma zamanı
     sürümü).
   - Yasak bayrak denetimi çekirdekte yeniden yapılmalı.
   - `risk`, çekirdeğin hesapladığından düşük olamaz.
   - `env_overrides` ve çalışma dizini dışı yollar reddedilmeli.
3. **ScopeDecision çekirdekte kalır.** Plugin kapsamı görmez ve değiştiremez; onay ekranındaki
   argv ile çalışan argv aynı nesnedir.

Sınır: süreç içi bugünkü modelde kötü niyetli bir plugin (2) numaralı doğrulamayı da
monkeypatch edebilir. Doğrulama dürüst hatalara karşı bugün, kötü niyete karşı ancak süreç
ayrımından sonra işe yarar.

### Protokol taslağı (JSON-RPC 2.0, stdin/stdout, satır başına mesaj)

```
→ {"jsonrpc":"2.0","id":1,"method":"describe","params":{}}
← {"jsonrpc":"2.0","id":1,"result":{"plugin_api":"1","manifest":{…},"parsers":["mytool_jsonl@1"]}}
→ {"jsonrpc":"2.0","id":2,"method":"build","params":{"request":{…},"workdir":"/ws/scans/0007"}}
← {"jsonrpc":"2.0","id":2,"result":{"argv":[…],"targets":[…],"risk":"active",…}}
→ {"jsonrpc":"2.0","id":3,"method":"parse","params":{"parser":"mytool_jsonl@1","raw_fd":3,"context":{…}}}
← {"jsonrpc":"2.0","id":3,"result":{"status":"OK","observations":[…],"warnings":[]}}
```

- Mesaj boyutu ve süre sınırları uygulanır.
- Plugin yalnızca yanıt verir; çekirdeğe istek gönderemez (tek yönlü).

---

## 4. İzin modeli taslağı

Manifestte, varsayılanı "hiçbir şey" olan bildirimsel bir bölüm:

```yaml
permissions:
  network: none            # none | [host:port, …]   (build/parse için gerekmez)
  read: [package]          # package = kendi dağıtım dizini; ek yollar açıkça
  write: []                # parse/build hiçbir yere yazmaz
  env: []                  # okunabilecek ortam değişkenleri (ör. API anahtarı adı)
  subprocess: false        # yürütme yalnızca çekirdekte
```

| Alan | Linux'ta uygulama | macOS/Windows | Gösterim |
|---|---|---|---|
| `network` | `none` → ağ ad alanı; liste → Landlock TCP portları (host bazlı kısıt Landlock'ta yok) | Uygulanamaz | `plugin install` uyarısında, `plugin list` sütununda |
| `read`/`write` | Landlock yol kuralları | Uygulanamaz | Aynı |
| `env` | Host süreci yalnızca bu değişkenlerle başlatılır (her platformda) | ✔ | Aynı |
| `subprocess` | seccomp `execve` yasağı | Uygulanamaz | Aynı |

- **Kural:** uygulanamayan izinler "**bildirimsel — bu sistemde uygulanmıyor**" diye
  gösterilir. Kullanıcı yanlış güvenlik hissine kapılmamalı.
- **Topluluk adaptörlerindeki karşılıkları:**
  - Nuclei ve Subfinder plugin'leri `network: none` ister. Araçların kendisi ağa çıkar, ama araç
    çekirdek tarafından ve kapsam kararıyla çalıştırılır; plugin kodu değil.
  - Subfinder'ın sağlayıcı API anahtarları aracın kendi yapılandırmasındadır; plugin `env`
    istemez.

---

## 5. İmzalama ve tedarik zinciri

### Bugün mümkün olanlar

| Mekanizma | Ne sağlar | Ne sağlamaz | Durum |
|---|---|---|---|
| **Trusted Publishing** (PyPI, OIDC) | Uzun ömürlü API anahtarı yok; yayın belirli bir CI iş akışına bağlı | İş akışını tetikleyebilen birinin kötü sürüm yayımlamasını | Yaygın |
| **PEP 740 attestation** (Sigstore) | Dosyanın hangi depo/iş akışından yayımlandığının imzalı kanıtı ("bu wheel şu depodan çıktı") | Kodun iyi niyetli olduğunu; **pip kurulumda doğrulamıyor** | PEP Final; PyPI Kasım 2024'ten beri destekliyor, trusted publishing + resmi GitHub action'da varsayılan |
| **Hash sabitleme** (`pip --require-hashes`, `uv.lock`, `pylock.toml`/PEP 751) | Kurulan dosyanın, kilitlenen dosyayla bit bit aynı olması | Kilitlenen dosyanın kendisi kötüyse onu "sadakatle" kurar | PEP 751 Final; pip/uv desteği deneysel aşamada |
| **sigstore-python / pypi-attestations** | Attestation'ı elle ya da CI'da doğrulama (`sigstore verify github`, `pypi-attestations verify`) | Otomatik kurulum zamanı politikası (pypi-attestations CLI'ı kararlı arayüz değil) | Araçlar mevcut |

### `verified` için pratik süreç (tek geliştiricinin sürdürebileceği)

1. **İnceleme** (`docs/plugin-guide/10-verified.md` kontrol listesi) ve CI kanıtı
   (`orbis plugin test . --verified`, pip-audit).
2. **Kaynak kanıtı:** bakımcı, incelediği sürümün PyPI attestation'ını bir kez doğrular
   (`sigstore verify github` ya da `pypi-attestations`); beklenen depo ve iş akışını kayda yazar.
3. **Kayıt girdisi** (`verified.yaml`), sürüm başına:
   ```yaml
   orbis-nuclei:
     versions:
       "0.2.0":
         wheel_sha256: "…"          # PyPI'deki wheel'in özeti
         files_sha256: "…"          # kurulu dosyaların (RECORD'daki .py/.yaml) birleşik özeti
         publisher: "github.com/Serhat-92/orbis-nuclei/.github/workflows/release.yml"
     reviewed: 2027-01-10
   ```
4. **Yükleme anı:** orbis, kurulu dağıtımın dosyalarını özetler ve kayıttaki
   `files_sha256` ile karşılaştırır. Uyuşmazlık varsa plugin `verified` değil `community`
   muamelesi görür ve yeniden onay ister. Bu yalnızca dosya okumadır, ağ gerekmez. Değiştirilmiş
   bir kurulumu ya da aynı sürüm numaralı farklı bir derlemeyi yakalar.
5. **Kullanıcıya önerilen kurulum:** `pip install --require-hashes -r` ile sabitlenmiş istek
   dosyası (kayıt bunu üretebilir).

**En küçük işe yarar sürüm:** (3) ve (4), yani `files_sha256` kaydı ve yüklemede karşılaştırma.
Yaklaşık bir günlük iş; dışa bağımlılık yok. Attestation doğrulaması (2) yalnızca bakımcının
inceleme anında, elle ya da CI'da yapılır. Kurulum zamanında otomatik doğrulama pip veya uv
desteklediğinde eklenir.

**Bağımlılık ağacı (S6):** onay yalnızca plugin sürümüne bağlı. Ek bir kural önerilir: plugin
`verified` ise kayıt, plugin'in **doğrudan** bağımlılıklarının sabit sürümlerini de tutar;
uyuşmazlıkta uyarı verilir. Bu, geçişli bağımlılıkları kapsamaz; tam çözüm plugin host'u
ayrı bir sanal ortamda kilitli bağımlılıklarla çalıştırmaktır (v1.0 sonrası).

---

## 6. Öneri

| Ne | Ne zaman | Azaltır | Azaltmaz |
|---|---|---|---|
| **A. Çekirdekte `CommandSpec` yeniden doğrulaması** (argv[0], hedefler ⊆ kapsam kararı, yasak bayraklar, risk tabanı, env, yollar) | v0.6 (closure öncesi ya da v0.7 başı; küçük) | Dürüst plugin hatasıyla kapsam dışına çıkma; ayrı sürece geçince S2'yi tamamen | Bugün süreç içi kötü niyetli plugin'i (doğrulamayı da değiştirebilir) |
| **B. `verified` kaydında dosya özeti + yüklemede karşılaştırma** | v0.6/v0.7 (≈1 gün) | Değiştirilmiş kurulum, aynı sürüm numaralı farklı derleme (T12'nin bir kısmı) | İncelenen kodun kendisindeki kötülüğü; geçişli bağımlılıkları |
| **C. orbis'in kendisi için trusted publishing + attestation** (PyPI yayınıyla) | v0.7 / ilk PyPI yayını | Yayın anahtarı hırsızlığı (T12) | Depoya erişimi olan saldırganı |
| **D. Kullanıcıya dönük uyarı metni** (README, rehber, `plugin install`) | v0.6 | Bilgilendirilmemiş onay | Hiçbir teknik tehdidi |
| **E. Plugin host: ayrı süreç + JSON-RPC** (build/explain/coverage/parse) | v0.7 | S2 (çalışma zamanı), çökme ve askıda kalma; A'yı gerçek bir sınır yapar | S1, S3, S5 (aynı kullanıcı) |
| **F. Linux sandbox: Landlock + ağ ad alanı (+ bwrap varsa), `execve` yasağı** | v0.7 (E ile) | S1, S3, S5, ağ sızdırma, ADR-003'ün atlatılması | S4 (yanlış sonuç); Landlock ABI'si düşük çekirdeklerde kısmi |
| **G. İzin bildirimi** (`permissions:`) ve gösterim | v0.7 (F ile) | Fazla yetki isteyen plugin'in fark edilmemesi | macOS/Windows'ta uygulanamaz (yalnızca gösterim) |
| **H. macOS/Windows sandbox, kapsayıcı modu, kurulum zamanı attestation doğrulaması, plugin başına kilitli sanal ortam** | v1.0 sonrası | Platform eşitliği, S6 | Bakım maliyeti yüksek |

**İlk adım: A + B + D.** Hepsi küçük ve bağımsız; mimariyi değiştirmeden yapılabilir. Plugin
host (E + F) için zemin hazırlarlar.

### Yazılması önerilen ADR'ler (taslaklar `docs/adr/` altında, durum: Önerildi)

- **ADR-010** — Plugin host: plugin kodu ayrı süreçte, JSON-RPC 2.0 ile.
- **ADR-011** — Plugin izinleri: bildirimsel manifest, Linux'ta uygulanır, diğer sistemlerde
  gösterilir.
- **ADR-012** — `verified` tedarik zinciri: dosya özeti sabitleme + inceleme anında attestation
  doğrulaması.
- **ADR-013** — Çekirdek, plugin çıktısını (`CommandSpec`, gözlemler) güvenilmez veri olarak
  doğrular.

---

## 7. Dürüst sınırlar

- **Hiçbir seçenek community plugin'e güvenme ihtiyacını tamamen kaldırmaz.**
  - Sandbox içindeki bir plugin bile tarama sonuçlarını yanlış raporlayabilir: bulgu gizleyebilir
    ya da uydurabilir (S4). orbis'in raporladığı güvenlik durumu plugin'in dürüstlüğüne bağlı
    kalır.
  - Plugin'in ürettiği argv çekirdekte doğrulansa bile, izinli bayrakların anlamı araca özgüdür.
    Kötü niyetli bir plugin, aracın zararsız görünen bir bayrağını kötüye kullanabilir.
- **Sandbox'ın kendi sınırları:**
  - Linux dışında gerçek kısıtlama yok.
  - Linux'ta çekirdek sürümüne (Landlock ABI) ve dağıtım politikasına (Ubuntu'nun kullanıcı ad
    alanı kısıtı) bağlı.
  - Çekirdek açıkları sandbox'ı aşabilir.
- **Kapsam dışı kalanlar:**
  - **Araçlar** (nuclei, subfinder) plugin değil, harici ikili dosyalardır ve kendi
    davranışlarıyla gelir. Örnek: nuclei'nin bağımlılığı cdncheck süreç başlarken Google DNS'e
    bir UDP `connect` yapar (`faz-6/nuclei-hardening`). Plugin izolasyonu bunu çözmez; araç
    düzeyinde ağ politikası ayrı bir konudur.
  - Tedarik zinciri imzaları "kimin yayımladığını" kanıtlar, "neyin güvenli olduğunu" değil.

### Önerilen kullanıcı uyarısı (README ve `docs/plugin-guide/09-guven.md`)

> **Plugin'ler kod çalıştırır.** Bir orbis plugin'ini onayladığınızda (`orbis plugin
> install`), o paketin kodu orbis ile aynı yetkide çalışır: dosyalarınızı okuyabilir, ağa
> erişebilir, workspace'inizdeki müşteri verisini görebilir ve tarama sonuçlarını
> değiştirebilir. `verified` işareti, bakımcıların o sürümü incelediğini gösterir; bir
> güvenlik sınırı değildir. Yalnızca kaynağını incelediğiniz ya da yayımlayanına
> güvendiğiniz plugin'leri onaylayın; sürüm değiştiğinde onay yeniden istenir. Hassas
> müşteri verisi içeren workspace'lerde community plugin kullanmayın.

---

## Denemeler (`docs/research/spikes/`)

| Deneme | Ne denendi | Sonuç |
|---|---|---|
| s1 | PEP 578 kancası `open`'ı reddederken `ctypes` ile libc `open/read` | Kanca atlatıldı; gizli dosya okundu |
| s2 | Landlock (ABI 7, ctypes, yetkisiz): yalnızca sistem dizinleri (okuma) ve bir çalışma dizini (okuma/yazma); TCP kuralı yok | Çalışma dizinine yazma izinli; ev dizinindeki anahtar `EACCES`; 127.0.0.1 TCP `EACCES` |
| s3 | `bwrap --unshare-all`, yalnızca `/usr` ve bir çalışma dizini | Ev dizini görünmez, ağ ulaşılamaz, Python çalışır |
| s4 | `build()`: süreç içi / her çağrıda yeni süreç / kalıcı süreç + JSON-RPC | 0,025 ms / ~166 ms / ~0,06 ms |

Ortam: Linux 6.18 (Landlock ABI 7), bubblewrap kurulu, Python 3.14; hepsi `unshare -rn`
içinde (yalnızca loopback).

---

## Faz 6 kapanışı için hatırlatma

Sıradaki dal **`faz-6/closure`**. Açılmadan önce 16.3'ün ilk maddesindeki soru hâlâ açık:
**"Projeye yabancı biri, yalnızca rehberi izleyerek bir adaptör yazdı mı?"** CI'daki rehber
yürüyüşü (`guide-walk`) ve topluluk adaptörleri (#32, çekirdeğe dokunmadan) teknik olarak
mümkün olduğunu gösteriyor. Ama spec'in istediği **gerçek harici katkı** henüz yok. Yapılmazsa
kapanış raporunda bu madde "kısmen" yazılmalı.

---

## Kaynaklar

Yalnızca resmi dokümantasyon, PEP'ler ve proje depoları/blogları.

- PEP 578 — Python Runtime Audit Hooks: https://peps.python.org/pep-0578/
- PEP 551 — Security transparency in the Python runtime: https://peps.python.org/pep-0551/
- PEP 740 — Index support for digital attestations: https://peps.python.org/pep-0740/
- PEP 751 — Lock file format (pylock.toml): https://peps.python.org/pep-0751/ ;
  https://packaging.python.org/specifications/pylock-toml/
- PyPI belgeleri — Attestations: https://docs.pypi.org/attestations/ ; güvenlik modeli:
  https://docs.pypi.org/attestations/security-model/ ; üretme:
  https://docs.pypi.org/attestations/producing-attestations/
- PyPI belgeleri — Trusted Publishers: https://docs.pypi.org/trusted-publishers/
- Index-hosted attestations spesifikasyonu:
  https://packaging.python.org/en/latest/specifications/index-hosted-attestations/
- PyPI blog — attestation desteği (2024-11-14):
  https://blog.pypi.org/posts/2024-11-14-pypi-now-supports-digital-attestations/
- PyPI blog — 2025 yıl değerlendirmesi (malware raporları):
  https://blog.pypi.org/posts/2025-12-31-pypi-2025-in-review
- PyPI blog — karantina: https://blog.pypi.org/posts/2024-12-30-quarantine/ ; oltalama olay
  raporu: https://blog.pypi.org/posts/2025-07-31-incident-report-phishing-attack/ ; litellm/telnyx
  olay raporu: https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/
- Sigstore blog — PyPI attestations GA: https://blog.sigstore.dev/pypi-attestations-ga/
- sigstore-python: https://github.com/sigstore/sigstore-python ; pypi-attestations:
  https://github.com/pypi/pypi-attestations
- "Are we PEP 740 yet?" (Trail of Bits, PyPA ile): https://trailofbits.github.io/are-we-pep740-yet/
- pip — Secure installs: https://pip.pypa.io/en/latest/topics/secure-installs/
- Linux çekirdeği — Landlock: https://docs.kernel.org/userspace-api/landlock.html
- Linux çekirdeği — Seccomp BPF: https://docs.kernel.org/userspace-api/seccomp_filter.html
- bubblewrap: https://github.com/containers/bubblewrap ; bwrap(1):
  https://man.archlinux.org/man/bwrap.1.en
- Ubuntu — AppArmor user namespace kısıtı:
  https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007
- Apple — App Sandbox: https://developer.apple.com/documentation/security/app-sandbox ;
  `sandbox-exec(1)` kılavuz sayfası (DEPRECATED notu)
- Microsoft — AppContainer isolation:
  https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation
- JSON-RPC 2.0: https://www.jsonrpc.org/specification
- Deno izin modeli (karşılaştırma için): https://docs.deno.com/runtime/fundamentals/security
- projectdiscovery/cdncheck (`init()` IPv6 yoklaması): https://github.com/projectdiscovery/cdncheck
  (v1.4.0, `cdncheck.go`)
