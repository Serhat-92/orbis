# CLI başvurusu

> `scripts/cli_reference.py` komut ağacından üretir; elle düzenlenmez.
>
> Diğer dil: [English](en/cli-reference.md).

## `orbis`

Modüler siber güvenlik keşif ve orkestrasyon platformu — yalnızca yetkili hedefler için.

```text
orbis [OPTIONS] COMMAND [ARGS]...
```

| Seçenekler | |
|---|---|
| `-w, --workspace <str>` | Bu komut için workspace |
| `--i-know-what-i-am-doing` | Root olarak çalışmaya izin ver (önerilmez) |
| `--version` | Sürümü yaz ve çık |
| `--json` | Makine tarafından okunur JSON çıktısı |
| `-q, --quiet` | Yalnızca hata ve sonuç (çıkış kodu, --json çıktısı) |
| `--no-color` | Renksiz çıktı (NO_COLOR ile aynı) |

| Komutlar | |
|---|---|
| `init` | Yeni bir workspace oluştur ve aktif yap. |
| `history` | Tarama geçmişi. |
| `doctor` | Araç ve adaptör sağlık kontrolü. |
| `diff` | İki çalışmayı kapsam farkında karşılaştır (Yeni / Değişti / Kaldırıldı / Doğrulanamadı). |
| `tui` | Terminal arayüzünü aç (klavye: ? tüm kısayollar). |
| `workspace` | Workspace yönetimi. |
| `scope` | Yetkili hedef kapsamı. |
| `scan` | Tarama başlat (önizleme + kapsam + onay). |
| `assets` | Türetilmiş varlık envanteri. |
| `findings` | Bulgular ve durum yaşam döngüsü. |
| `workflow` | Workflow tanımları (Faz 4: doğrulama ve özet). |
| `kb` | Yerleşik bilgi sistemi. |
| `suggest` | Sonraki adım önerileri (workflow v1). |
| `report` | Rapor üretimi. |
| `import` | Dış tarama içe aktarma. |
| `config` | Kullanıcı yapılandırması (config.toml). |
| `plugin` | Plugin'ler: keşif, doğrulama, onay. |
| `replay` | Ham çıktıyı hedefe dokunmadan yeniden ayrıştır (replay). |

### `orbis init`

Yeni bir workspace oluştur ve aktif yap.

```text
orbis init [OPTIONS] {name}
```

| Argümanlar | |
|---|---|
| `name <str>` | Workspace adı (a-z, 0-9, . _ -) [required] |

| Seçenekler | |
|---|---|
| `--advanced` | Advanced Mode ile başlat |
| `--accept-terms` | Yetkili kullanım beyanını etkileşimsiz kabul et |

### `orbis history`

Tarama geçmişi.

```text
orbis history [OPTIONS]
```

| Seçenekler | |
|---|---|
| `--limit <int range>` | [default: 30; x>=1] |
| `--offset <int range>` | Baştan atlanacak kayıt sayısı [default: 0; x>=0] |

### `orbis doctor`

Araç ve adaptör sağlık kontrolü.

```text
orbis doctor [OPTIONS]
```

### `orbis diff`

İki çalışmayı kapsam farkında karşılaştır (Yeni / Değişti / Kaldırıldı / Doğrulanamadı).

```text
orbis diff [OPTIONS] [old] [new]
```

| Argümanlar | |
|---|---|
| `old <str>` | Eski tarama(lar): 0001 veya 0001,0002 |
| `new <str>` | Yeni tarama(lar) |

| Seçenekler | |
|---|---|
| `--last <int>` | Son iki çalışma: her araç+hedef için en son tarama ile bir öncekini |
| `--tool <str>` | --last ile: yalnızca bu araç |
| `--type <list[host\|service\|endpoint\|technology]>` | Yalnızca bu varlık türleri (birden çok verilebilir) |
| `--changes-only` | UNCHANGED satırlarını gizle |

### `orbis tui`

Terminal arayüzünü aç (klavye: ? tüm kısayollar).

```text
orbis tui [OPTIONS]
```

### `orbis workspace`

Workspace yönetimi.

```text
orbis workspace [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `list` | Workspace'leri listele. |
| `use` | Aktif workspace'i seç. |
| `info` | Aktif workspace özeti. |
| `rebuild` | Türetilmiş her şeyi tüm gözlemlerden yeniden hesapla (envanter, kapsam, çelişki, bulgu). |

#### `orbis workspace list`

Workspace'leri listele.

```text
orbis workspace list [OPTIONS]
```

#### `orbis workspace use`

Aktif workspace'i seç.

```text
orbis workspace use [OPTIONS] {name}
```

| Argümanlar | |
|---|---|
| `name <str>` | Workspace adı [required] |

#### `orbis workspace info`

Aktif workspace özeti.

```text
orbis workspace info [OPTIONS]
```

#### `orbis workspace rebuild`

Türetilmiş her şeyi tüm gözlemlerden yeniden hesapla (envanter, kapsam, çelişki, bulgu).

Taramalardan sonra türetme artımlıdır; bu komut tam yeniden değerlendirmedir. Kararlar (bulgu durumları, birleştirmeler, çözümler, öneri kararları) korunur. Ağ kullanmaz.

```text
orbis workspace rebuild [OPTIONS]
```

### `orbis scope`

Yetkili hedef kapsamı.

```text
orbis scope [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `add` | Kapsama bir include kuralı ekle. |
| `exclude` | Bir hedefi hariç tut (exclude her zaman kazanır). |
| `remove` | Bir kuralı kaldır. |
| `list` | Kapsam kurallarını listele. |
| `check` | Bir hedefin kapsam kararını göster (hiçbir şey çalıştırmaz). |
| `candidates` | Keşfedilen, kapsam kararı bekleyen ad ve IP'ler (aday akışı). |

#### `orbis scope add`

Kapsama bir include kuralı ekle.

```text
orbis scope add [OPTIONS] {target}
```

| Argümanlar | |
|---|---|
| `target <str>` | IP, CIDR, alan adı, *.wildcard, URL veya port listesi [required] |

| Seçenekler | |
|---|---|
| `--tests <str>` | ör. active-discovery,active-web |
| `--kind <domain\|wildcard\|ip\|cidr\|url\|port>` | Kural türünü açıkça belirt |
| `--note <str>` | Kurala eklenecek not |
| `-y, --yes` | Geniş CIDR onayını atla |

#### `orbis scope exclude`

Bir hedefi hariç tut (exclude her zaman kazanır).

```text
orbis scope exclude [OPTIONS] {target}
```

| Argümanlar | |
|---|---|
| `target <str>` | IP, CIDR, alan adı, *.wildcard, URL veya port listesi [required] |

| Seçenekler | |
|---|---|
| `--kind <domain\|wildcard\|ip\|cidr\|url\|port>` |  |
| `--note <str>` | Kurala eklenecek not |

#### `orbis scope remove`

Bir kuralı kaldır.

```text
orbis scope remove [OPTIONS] {rule_id}
```

| Argümanlar | |
|---|---|
| `rule_id <str>` | Kural kimliği, ör. r1 (scope list) [required] |

#### `orbis scope list`

Kapsam kurallarını listele.

```text
orbis scope list [OPTIONS]
```

#### `orbis scope check`

Bir hedefin kapsam kararını göster (hiçbir şey çalıştırmaz).

```text
orbis scope check [OPTIONS] {target}
```

| Argümanlar | |
|---|---|
| `target <str>` | Hedef: IP, alan adı veya URL [required] |

| Seçenekler | |
|---|---|
| `--test <passive\|active-discovery\|active-web\|intrusive>` | Test türü [default: active-discovery] |
| `--ports <str>` | Port listesi, ör. 22,80 (port kurallarıyla da denetlenir) |

#### `orbis scope candidates`

Keşfedilen, kapsam kararı bekleyen ad ve IP'ler (aday akışı).

```text
orbis scope candidates [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `accept` | Adayı kapsama ekle (yeni include kuralı). |
| `reject` | Adayı hariç tut (yeni exclude kuralı). |

#### `orbis scope candidates accept`

Adayı kapsama ekle (yeni include kuralı).

```text
orbis scope candidates accept [OPTIONS] {value}
```

| Argümanlar | |
|---|---|
| `value <str>` | Aday ad ya da IP (scope candidates listesinden) [required] |

| Seçenekler | |
|---|---|
| `--tests <str>` | ör. active-discovery,active-web |
| `--note <str>` | Kurala eklenecek not |

#### `orbis scope candidates reject`

Adayı hariç tut (yeni exclude kuralı).

```text
orbis scope candidates reject [OPTIONS] {value}
```

| Argümanlar | |
|---|---|
| `value <str>` | Aday ad ya da IP (scope candidates listesinden) [required] |

| Seçenekler | |
|---|---|
| `--note <str>` | Kurala eklenecek not |

### `orbis scan`

Tarama başlat (önizleme + kapsam + onay).

```text
orbis scan [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `services` | Port + servis keşfi (Nmap). |
| `web` | Web teknolojisi tespiti (WhatWeb veya httpx). |
| `run` | Belirli bir adaptörü doğrudan çalıştır. |

#### `orbis scan services`

Port + servis keşfi (Nmap).

```text
orbis scan services [OPTIONS] {targets}...
```

| Argümanlar | |
|---|---|
| `targets... <list[str]>` | IP, CIDR veya alan adı [required] |

| Seçenekler | |
|---|---|
| `-p, --profile <str>` | fast \| standard \| deep \| custom [default: standard] |
| `--ports <str>` | Açık port listesi, ör. 22,80,8000-8100 |
| `--raw-args <str>` | Advanced Mode: ek nmap argümanları |
| `--advanced` | Bu komut için Advanced Mode |
| `--dry-run` | Yalnızca önizle, çalıştırma |
| `-y, --yes` | Onayı atla (MÜDAHALECİ ve sudo hariç) |
| `--explain / --no-explain` | Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık) |
| `--timeout <int>` | Zaman aşımı, saniye (verilmezse profilin değeri) |
| `--sudo` | Root gerektiren parametrelerde yalnızca aracı sudo ile çalıştır |

#### `orbis scan web`

Web teknolojisi tespiti (WhatWeb veya httpx).

```text
orbis scan web [OPTIONS] {urls}...
```

| Argümanlar | |
|---|---|
| `urls... <list[str]>` | http(s) URL'leri [required] |

| Seçenekler | |
|---|---|
| `-t, --tool <str>` | whatweb \| httpx [default: whatweb] |
| `-p, --profile <str>` | [default: standard] |
| `--raw-args <str>` | Advanced Mode: araca ek ham argümanlar; yasak bayraklar reddedilir |
| `--advanced` | Bu komut için Advanced Mode |
| `--dry-run` | Yalnızca önizle, çalıştırma |
| `-y, --yes` | Onayı atla (MÜDAHALECİ ve sudo hariç) |
| `--explain / --no-explain` | Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık) |
| `--timeout <int>` | Zaman aşımı, saniye (verilmezse profilin değeri) |
| `--favicon` | httpx: her URL'nin aynı kökenindeki /favicon.ico'yu ayrı bir hedef olarak da yokla (korelasyon Seviye 3; kendi kapsam kararıyla) |

#### `orbis scan run`

Belirli bir adaptörü doğrudan çalıştır.

```text
orbis scan run [OPTIONS] {adapter} {targets}...
```

| Argümanlar | |
|---|---|
| `adapter <str>` | Adaptör: nmap, ffuf, gobuster, whatweb, httpx … [required] |
| `targets... <list[str]>` | Hedef(ler) [required] |

| Seçenekler | |
|---|---|
| `-p, --profile <str>` | [default: standard] |
| `-w, --wordlist <path>` | Wordlist (ffuf, gobuster) |
| `--ports <str>` | Port listesi, ör. 22,80,8000-8100 (yalnızca nmap) |
| `--raw-args <str>` | Advanced Mode: araca ek ham argümanlar; yasak bayraklar reddedilir |
| `--advanced` | Bu komut için Advanced Mode |
| `--dry-run` | Yalnızca önizle, çalıştırma |
| `-y, --yes` | Onayı atla (MÜDAHALECİ ve sudo hariç) |
| `--explain / --no-explain` | Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık) |
| `--timeout <int>` | Zaman aşımı, saniye (verilmezse profilin değeri) |
| `--sudo` | Root gerektiren parametrelerde yalnızca aracı sudo ile çalıştır |

### `orbis assets`

Türetilmiş varlık envanteri.

```text
orbis assets [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `list` | Varlıkları listele (--limit/--offset ile sayfa sayfa; sıra değişmez). |
| `show` | Varlık ağacı ve kaynakları (kanıt zinciri). |
| `resolve` | Çelişkili bir niteliğin öncelikli değerini seç (gözlemler silinmez). |
| `merge` | İki kaydı aynı varlık olarak bağla. |
| `unmerge` | Bir birleştirmeyi geri al. |
| `suggestions` | Korelasyon Seviye 3: 'bu iki kayıt aynı varlık olabilir' önerileri. |

#### `orbis assets list`

Varlıkları listele (--limit/--offset ile sayfa sayfa; sıra değişmez).

```text
orbis assets list [OPTIONS]
```

| Seçenekler | |
|---|---|
| `--type <str>` | host \| service \| endpoint \| technology [default: host] |
| `--limit <int range>` | En çok bu kadar kayıt [x>=1] |
| `--offset <int range>` | Baştan atlanacak kayıt sayısı [default: 0; x>=0] |

#### `orbis assets show`

Varlık ağacı ve kaynakları (kanıt zinciri).

```text
orbis assets show [OPTIONS] {ip}
```

| Argümanlar | |
|---|---|
| `ip <str>` | IP adresi [required] |

#### `orbis assets resolve`

Çelişkili bir niteliğin öncelikli değerini seç (gözlemler silinmez).

```text
orbis assets resolve [OPTIONS] {service}
```

| Argümanlar | |
|---|---|
| `service <str>` | Servis: 192.0.2.10:tcp/80 veya 192.0.2.10:80 [required] |

| Seçenekler | |
|---|---|
| `--attr <str>` | state \| product \| version [required] |
| `--value <str>` | Gözlenmiş değerlerden biri |
| `--note <str>` | Neden bu değer (denetim günlüğüne yazılır) |
| `--clear` | Çözümü kaldır; güvenilirlik tablosu geçerli |

#### `orbis assets merge`

İki kaydı aynı varlık olarak bağla. Geri alınabilir; kapsamı genişletmez.

```text
orbis assets merge [OPTIONS] {canonical} {alias}
```

| Argümanlar | |
|---|---|
| `canonical <str>` | Kanonik kayıt (IP veya ad) [required] |
| `alias <str>` | Kanonik kayda bağlanacak kayıt [required] |

| Seçenekler | |
|---|---|
| `--note <str>` | Karara eklenecek not |

#### `orbis assets unmerge`

Bir birleştirmeyi geri al.

```text
orbis assets unmerge [OPTIONS] {alias}
```

| Argümanlar | |
|---|---|
| `alias <str>` | Ayrılacak takma ad kaydı [required] |

#### `orbis assets suggestions`

Korelasyon Seviye 3: 'bu iki kayıt aynı varlık olabilir' önerileri. Hiçbir zaman kendiliğinden birleştirmez; kabul = assets merge, ret kalıcıdır.

```text
orbis assets suggestions [OPTIONS] COMMAND [ARGS]...
```

| Seçenekler | |
|---|---|
| `--state <str>` | open \| accepted \| rejected \| all (varsayılan: open) [default: open] |

| Komutlar | |
|---|---|
| `accept` | Öneriyi kabul et: iki kaydı birleştirir (assets merge); geri almak: assets unmerge. |
| `reject` | Öneriyi reddet: karar kaydedilir, aynı çift bir daha önerilmez. |

#### `orbis assets suggestions accept`

Öneriyi kabul et: iki kaydı birleştirir (assets merge); geri almak: assets unmerge.

```text
orbis assets suggestions accept [OPTIONS] {short_id}
```

| Argümanlar | |
|---|---|
| `short_id <str>` | Öneri kimliği (S-0001) [required] |

| Seçenekler | |
|---|---|
| `--canonical <str>` | Kanonik kayıt (varsayılan: öneride A) |
| `--note <str>` | Karara eklenecek not |

#### `orbis assets suggestions reject`

Öneriyi reddet: karar kaydedilir, aynı çift bir daha önerilmez.

```text
orbis assets suggestions reject [OPTIONS] {short_id}
```

| Argümanlar | |
|---|---|
| `short_id <str>` | Öneri kimliği (S-0001) [required] |

| Seçenekler | |
|---|---|
| `--note <str>` | Karara eklenecek not |

### `orbis findings`

Bulgular ve durum yaşam döngüsü.

```text
orbis findings [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `list` | Bulguları listele (--limit/--offset ile sayfa sayfa; sıra değişmez). |
| `show` | Bulgu ayrıntısı, kanıt zinciri ve durum geçmişi. |
| `status` | Bulgunun durumunu değiştir (kayıt altına alınır ve denetlenir). |

#### `orbis findings list`

Bulguları listele (--limit/--offset ile sayfa sayfa; sıra değişmez).

```text
orbis findings list [OPTIONS]
```

| Seçenekler | |
|---|---|
| `--status <str>` | open \| confirmed \| resolved \| false_positive \| accepted_risk |
| `--severity <str>` | info \| low \| … \| critical |
| `--limit <int range>` | En çok bu kadar kayıt [x>=1] |
| `--offset <int range>` | Baştan atlanacak kayıt sayısı [default: 0; x>=0] |

#### `orbis findings show`

Bulgu ayrıntısı, kanıt zinciri ve durum geçmişi.

```text
orbis findings show [OPTIONS] {finding_id}
```

| Argümanlar | |
|---|---|
| `finding_id <str>` | Örnek: F-0001 [required] |

#### `orbis findings status`

Bulgunun durumunu değiştir (kayıt altına alınır ve denetlenir).

```text
orbis findings status [OPTIONS] {finding_id} {new}
```

| Argümanlar | |
|---|---|
| `finding_id <str>` | Örnek: F-0001 [required] |
| `new <str>` | open \| confirmed \| resolved \| false_positive \| accepted_risk [required] |

| Seçenekler | |
|---|---|
| `--note <str>` | Gerekçe (false_positive/accepted_risk için zorunlu) |

### `orbis workflow`

Workflow tanımları (Faz 4: doğrulama ve özet).

```text
orbis workflow [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `validate` | Şema, bağımlılık, döngü, tip ve adaptör kontrolü. |
| `show` | Çalıştırmadan önce gösterilecek özet: adımlar, risk, test türleri, onaylar, kapsam. |
| `run` | Workflow'u çalıştır: önce risk özeti ve onay, sonra görevler (çıkış: 0 tamam, 1 hata, 4 iptal, 6 onay bekliyor). |
| `resume` | Kaldığı yerden sürdür. |
| `approve` | Onay bekleyen görevi onayla ve çalışmayı sürdür. |
| `decline` | Onay bekleyen görevi reddet (DECLINED; asla yeniden denenmez). |
| `status` | Çalışma ve görev durumları. |
| `cancel` | Çalışmayı iptal et: yürüten süreç varsa SIGTERM alır (araçlar süreç gruplarıyla sonlandırılır), yoksa durum doğrudan CANCELLED olur. |
| `list` | orbis ile gelen workflow şablonları. |
| `history` | Workflow çalışma geçmişi (en yeni önce). |

#### `orbis workflow validate`

Şema, bağımlılık, döngü, tip ve adaptör kontrolü.

```text
orbis workflow validate [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <str>` | Workflow YAML dosyası veya şablon adı (workflow list) [required] |

| Seçenekler | |
|---|---|
| `-i, --input <list[str]>` | ad=değer (kapsam kontrolü için) |
| `--check-tools / --no-check-tools` | araç sağlığı [default: check-tools] |

#### `orbis workflow show`

Çalıştırmadan önce gösterilecek özet: adımlar, risk, test türleri, onaylar, kapsam.

```text
orbis workflow show [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <str>` | Workflow YAML dosyası veya şablon adı (workflow list) [required] |

| Seçenekler | |
|---|---|
| `-i, --input <list[str]>` | ad=değer (kapsam kontrolü için) |
| `--check-tools / --no-check-tools` | araç sağlığı [default: check-tools] |

#### `orbis workflow run`

Workflow'u çalıştır: önce risk özeti ve onay, sonra görevler (çıkış: 0 tamam, 1 hata, 4 iptal, 6 onay bekliyor).

```text
orbis workflow run [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <str>` | Workflow YAML dosyası veya şablon adı (workflow list) [required] |

| Seçenekler | |
|---|---|
| `-i, --input <list[str]>` | ad=değer |
| `-y, --yes` | Başlatma onayını atla (adım onayları ayrı) |
| `--non-interactive` | Onay gereken adımda dur (workflow approve ile sür) |
| `--dry-run` | Yalnızca önizle: çalışma oluşmaz, hiçbir süreç başlamaz |

#### `orbis workflow resume`

Kaldığı yerden sürdür. Tamamlanan görevler tekrar çalışmaz; yarım kalanlar onay ister.

```text
orbis workflow resume [OPTIONS] {run_id}
```

| Argümanlar | |
|---|---|
| `run_id <str>` | Çalışma kimliği, ör. R-0001 [required] |

| Seçenekler | |
|---|---|
| `--non-interactive` | Onay gereken adımda dur (workflow approve ile sür) |

#### `orbis workflow approve`

Onay bekleyen görevi onayla ve çalışmayı sürdür. MÜDAHALECİ görev güçlü onay ister.

```text
orbis workflow approve [OPTIONS] {run_id} {task}
```

| Argümanlar | |
|---|---|
| `run_id <str>` | Çalışma kimliği [required] |
| `task <str>` | Görev etiketi (adim[öğe]) veya adım kimliği [required] |

| Seçenekler | |
|---|---|
| `--all` | Adımın onay bekleyen tüm öğeleri |
| `--no-continue` | Yalnızca onayla, sürdürme |
| `--non-interactive` | Onay gereken adımda dur (workflow approve ile sür) |

#### `orbis workflow decline`

Onay bekleyen görevi reddet (DECLINED; asla yeniden denenmez).

```text
orbis workflow decline [OPTIONS] {run_id} {task}
```

| Argümanlar | |
|---|---|
| `run_id <str>` | Çalışma kimliği [required] |
| `task <str>` | Görev etiketi veya adım kimliği [required] |

| Seçenekler | |
|---|---|
| `--all` | Adımın onay bekleyen tüm öğeleri |
| `--no-continue` | Yalnızca reddet, sürdürme |

#### `orbis workflow status`

Çalışma ve görev durumları.

```text
orbis workflow status [OPTIONS] [run_id]
```

| Argümanlar | |
|---|---|
| `run_id <str>` | Boşsa tüm çalışmalar |

#### `orbis workflow cancel`

Çalışmayı iptal et: yürüten süreç varsa SIGTERM alır (araçlar süreç gruplarıyla sonlandırılır), yoksa durum doğrudan CANCELLED olur.

```text
orbis workflow cancel [OPTIONS] {run_id}
```

| Argümanlar | |
|---|---|
| `run_id <str>` | Çalışma kimliği [required] |

#### `orbis workflow list`

orbis ile gelen workflow şablonları.

```text
orbis workflow list [OPTIONS]
```

#### `orbis workflow history`

Workflow çalışma geçmişi (en yeni önce).

```text
orbis workflow history [OPTIONS]
```

| Seçenekler | |
|---|---|
| `-n, --limit <int>` | [default: 20] |

### `orbis kb`

Yerleşik bilgi sistemi.

```text
orbis kb [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `tool` | Araç açıklaması. |
| `param` | Parametre açıklaması (ör. |
| `error` | Hata kodu açıklaması. |

#### `orbis kb tool`

Araç açıklaması.

```text
orbis kb tool [OPTIONS] {tool}
```

| Argümanlar | |
|---|---|
| `tool <str>` | Araç, ör. nmap [required] |

#### `orbis kb param`

Parametre açıklaması (ör. orbis kb param nmap -- -sV).

```text
orbis kb param [OPTIONS] {tool} {param}
```

| Argümanlar | |
|---|---|
| `tool <str>` | Araç, ör. nmap [required] |
| `param <str>` | Parametre, ör. -sV (tireyle başlıyorsa önce --) [required] |

#### `orbis kb error`

Hata kodu açıklaması.

```text
orbis kb error [OPTIONS] {code}
```

| Argümanlar | |
|---|---|
| `code <str>` | Hata kodu, ör. E1001 [required] |

### `orbis suggest`

Sonraki adım önerileri (workflow v1).

```text
orbis suggest [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `run` | Bir öneriyi önizle; onay verilirse çalıştır. |

#### `orbis suggest run`

Bir öneriyi önizle; onay verilirse çalıştır.

```text
orbis suggest run [OPTIONS] {number}
```

| Argümanlar | |
|---|---|
| `number <int>` | Öneri numarası [required] |

| Seçenekler | |
|---|---|
| `--dry-run` | Yalnızca önizle, çalıştırma |
| `-y, --yes` | Onayı atla (MÜDAHALECİ ve sudo hariç) |

### `orbis report`

Rapor üretimi.

```text
orbis report [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `generate` | Kanıt bağlantılı rapor üret (Markdown, tek dosya HTML veya şemalı JSON). |

#### `orbis report generate`

Kanıt bağlantılı rapor üret (Markdown, tek dosya HTML veya şemalı JSON).

```text
orbis report generate [OPTIONS]
```

| Seçenekler | |
|---|---|
| `-f, --format <str>` | md \| html \| json [default: md] |
| `--name <str>` | Dosya adı (reports/ altında; verilmezse report-<UTC zaman>) |
| `-o, --output <path>` | Ek kopya yolu; var olan dosyanın üzerine yazılmaz (rapor yine reports/ altında) |
| `--diff ESKİ YENİ` | Değişiklikler bölümünde bu taramaları karşılaştır (ör. --diff 0001 0004 veya 0001,0002 0003); varsayılan son iki çalışma |

### `orbis import`

Dış tarama içe aktarma.

```text
orbis import [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `nmap` | Platform dışında çalıştırılmış bir Nmap taramasını içe aktar. |

#### `orbis import nmap`

Platform dışında çalıştırılmış bir Nmap taramasını içe aktar.

```text
orbis import nmap [OPTIONS] {file}
```

| Argümanlar | |
|---|---|
| `file <path>` | Nmap XML çıktısı (-oX) [required] |

### `orbis config`

Kullanıcı yapılandırması (config.toml).

```text
orbis config [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `get` | Bir ayarın değerini göster. |
| `set` | Bir ayarı config.toml'a yaz. |
| `list` | Tüm ayarları listele. |

#### `orbis config get`

Bir ayarın değerini göster.

```text
orbis config get [OPTIONS] {key}
```

| Argümanlar | |
|---|---|
| `key <str>` | Anahtar, ör. ui.language [required] |

#### `orbis config set`

Bir ayarı config.toml'a yaz.

```text
orbis config set [OPTIONS] {key} {value}
```

| Argümanlar | |
|---|---|
| `key <str>` | Anahtar, ör. ui.language [required] |
| `value <str>` | Değer [required] |

#### `orbis config list`

Tüm ayarları listele.

```text
orbis config list [OPTIONS]
```

### `orbis plugin`

Plugin'ler: keşif, doğrulama, onay.

```text
orbis plugin [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `list` | Plugin'ler: kimlik, sürüm, kaynak, güven, plugin_api, sağlık ve durum. |
| `validate` | Manifest ve paket tanımını doğrula (plugin kodu çalıştırılmaz). |
| `test` | Plugin'i SDK sözleşme testlerinden geçir (kod bu makinede içe aktarılır, araç çalışmaz). |
| `dev` | Yerel plugin'i geliştirici modunda yükle (güven: local). |
| `install` | Kurulu bir plugin paketini onayla (indirme yok). |
| `revoke` | Bir plugin paketinin onayını geri al (kodu bir daha yüklenmez; paket kurulu kalır). |

#### `orbis plugin list`

Plugin'ler: kimlik, sürüm, kaynak, güven, plugin_api, sağlık ve durum.

```text
orbis plugin list [OPTIONS]
```

| Seçenekler | |
|---|---|
| `--health / --no-health` | Araç sağlığını da kontrol et (sürüm sorgusu) [default: health] |

#### `orbis plugin validate`

Manifest ve paket tanımını doğrula (plugin kodu çalıştırılmaz).

```text
orbis plugin validate [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <path>` | Plugin dizini veya manifest dosyası [required] |

#### `orbis plugin test`

Plugin'i SDK sözleşme testlerinden geçir (kod bu makinede içe aktarılır, araç çalışmaz).

```text
orbis plugin test [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <path>` | Plugin dizini (pyproject.toml) [required] |

| Seçenekler | |
|---|---|
| `--update-golden` | Golden dosyalarını parser çıktısıyla yeniden yaz |
| `--verified` | verified kabul kriterleri: uyarılar da başarısızlıktır |

#### `orbis plugin dev`

Yerel plugin'i geliştirici modunda yükle (güven: local). Kod bu makinede çalışır.

```text
orbis plugin dev [OPTIONS] {path}
```

| Argümanlar | |
|---|---|
| `path <path>` | Geliştirilen plugin'in dizini (pyproject.toml) [required] |

| Seçenekler | |
|---|---|
| `--off` | Geliştirici modundan çıkar |

#### `orbis plugin install`

Kurulu bir plugin paketini onayla (indirme yok). Onay olmadan kodu yüklenmez.

```text
orbis plugin install [OPTIONS] {dist_name}
```

| Argümanlar | |
|---|---|
| `dist_name <str>` | pip/uv ile kurulmuş dağıtım adı [required] |

| Seçenekler | |
|---|---|
| `-y, --yes` | Uyarıyı okudum; onayla |

#### `orbis plugin revoke`

Bir plugin paketinin onayını geri al (kodu bir daha yüklenmez; paket kurulu kalır).

```text
orbis plugin revoke [OPTIONS] {dist_name}
```

| Argümanlar | |
|---|---|
| `dist_name <str>` | Dağıtım adı [required] |

### `orbis replay`

Ham çıktıyı hedefe dokunmadan yeniden ayrıştır (replay).

```text
orbis replay [OPTIONS] COMMAND [ARGS]...
```

| Komutlar | |
|---|---|
| `run` | Ham çıktıyı yeniden ayrıştır; yeni gözlemler ayrı saklanır, envanter değişmez. |
| `diff` | Etkin gözlemler ile replay gözlemleri: eklenen, kaybolan, değişen (tür + konu anahtarı). |
| `apply` | Replay gözlemlerini etkin yap; envanter yeniden türetilir. |
| `list` | Replay kayıtları. |

#### `orbis replay run`

Ham çıktıyı yeniden ayrıştır; yeni gözlemler ayrı saklanır, envanter değişmez.

```text
orbis replay run [OPTIONS] {scan}
```

| Argümanlar | |
|---|---|
| `scan <str>` | Tarama kimliği, ör. 0001 [required] |

| Seçenekler | |
|---|---|
| `--parser <str>` | Parser kimliği@sürüm (varsayılan: taramanınki) |

#### `orbis replay diff`

Etkin gözlemler ile replay gözlemleri: eklenen, kaybolan, değişen (tür + konu anahtarı).

```text
orbis replay diff [OPTIONS] {scan} [replay]
```

| Argümanlar | |
|---|---|
| `scan <str>` | Tarama kimliği [required] |
| `replay <str>` | Replay kimliği (varsayılan: en son) |

#### `orbis replay apply`

Replay gözlemlerini etkin yap; envanter yeniden türetilir. Eski gözlemler silinmez.

```text
orbis replay apply [OPTIONS] {scan} {replay}
```

| Argümanlar | |
|---|---|
| `scan <str>` | Tarama kimliği [required] |
| `replay <str>` | Replay kimliği, ör. P-0001 [required] |

| Seçenekler | |
|---|---|
| `-y, --yes` | Onay sorma |

#### `orbis replay list`

Replay kayıtları.

```text
orbis replay list [OPTIONS] [scan]
```

| Argümanlar | |
|---|---|
| `scan <str>` | Tarama kimliği (boşsa tümü) |
