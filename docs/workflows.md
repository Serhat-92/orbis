# Workflow'lar

Workflow, araçlar arasında **kontrollü** veri aktarımıdır: bir adımın kapsam içi sonucu bir
sonrakinin girdisi olur. Workflow, doğrudan CLI kullanımına göre **hiçbir doğrulamayı atlamaz**:
her araç görevi tek başına `orbis scan …` ile aynı yoldan geçer (girdi doğrulaması, kapsam
kararı, IP sabitleme, önizleme, onay). Kaynak: proje tanıtımı Bölüm 11.

## Hızlı başlangıç

```bash
orbis workflow list                                              # gelen şablonlar
orbis workflow show web-recon-basic -i target=10.10.10.5         # risk özeti, kapsam kontrolü
orbis workflow run web-recon-basic -i target=10.10.10.5 --dry-run   # önizle, hiçbir şey çalışmaz
orbis workflow run web-recon-basic -i target=10.10.10.5          # özet + onay, sonra görevler
orbis workflow status R-0001 · orbis workflow history
```

## Şablonlar

| Şablon | Adımlar | Onay | Not |
|---|---|---|---|
| `web-recon-basic` | nmap → HTTP servislerini seç → whatweb → ffuf → rapor | ffuf (AKTİF) | Ek D. `ports` girdisi var. |
| `quick-inventory` | nmap → rapor | yok | Web aracı çalıştırmaz. |
| `dns-recon` | dnsx → rapor | yok | Tarama yapmaz; kapsam dışına çözümlenen adlar **aday** olur. |

Şablonlar paketle gelir ve diğer workflow dosyalarıyla aynı doğrulamadan geçer. Spec Ek D'den
iki fark: platformla birlikte geldikleri için `min_platform` alanı yoktur; Nmap kullananlarda
`ports` girdisi vardır (kapsamda port kuralı varken Nmap açık port listesi ister). Varsayılan
liste yaygın portlardır; önizlemede taranacak portlar her zaman görünür.

Kendi workflow'unuz için bir şablonu kopyalayıp düzenleyin ve dosya yolunu verin:
`orbis workflow validate benim.yaml`.

## Dosya biçimi (özet)

```yaml
id: web-recon-basic          # küçük harf, rakam, '-'
name: "Temel web keşfi"
version: 1
inputs:
  target: {type: network_target, required: true}   # network_target | url | hostname | profile | string
settings:
  max_parallel: 2            # global sınırı yalnızca daraltır
  on_failure: continue       # stop | continue (adım bazında ezilebilir)
steps:
  - id: services
    uses: nmap               # adaptör veya builtin/select, builtin/report
    with: {targets: "${inputs.target}", ports: "22,80", profile: standard}
    timeout: 1800
  - id: http_services
    uses: builtin/select
    needs: [services]
    with: {from: services, where: {name: {in: [http, https]}, state: open}}
  - id: tech
    uses: whatweb
    needs: [http_services]
    for_each: http_services  # öğe başına ayrı görev
    when: {step: http_services, has_results: true}
    approval: auto           # auto | required | by_risk (varsayılan)
    retry: {max_attempts: 2, on: [TIMEOUT], backoff_seconds: 30}
    with: {url: "${item.url}"}
```

Yüklemede: bilinmeyen alan, döngü, tip uyumsuzluğu, bilinmeyen adaptör, profil, timeout üst sınırı
ve `approval: auto`'nun riskli adımda kullanımı reddedilir; tüm sorunlar birlikte gösterilir
(`orbis workflow validate`).

**İfadeler (T7).** Yalnızca `${inputs.x}`, `${item.x}`, `${steps.id.x}`. Aritmetik, indeks,
çağrı, filtre, Jinja (`{{ }}`) ve kabuk ikamesi (`$(…)`, ters tırnak) reddedilir. Yerleştirilen
değer yeniden yorumlanmaz ve adaptörün normal girdi doğrulamasından geçer. Filtre operatörleri:
`eq`, `ne`, `in`, `not_in`, `gt`, `gte`, `lt`, `lte`, `exists`, `contains` (`regex` ReDoS
nedeniyle bilinçli olarak yok).

**`builtin/select`** yalnızca kaynak adımın **bu çalışmadaki** taramalarından türeyen ve
yalnızca **kapsam içi** varlıkları döndürür. Adaylar hiçbir koşulda bir görevin girdisi olmaz.

## Onaylar

| `approval` | Davranış |
|---|---|
| `auto` | Onay istenmez; yalnızca PASİF ve AKTİF-HAFİF adımlarda geçerlidir. |
| `required` | Her görev onay ister. |
| `by_risk` (varsayılan) | AKTİF ve üstü onay ister. |

- Her görevin önizlemesi (komut, risk, kapsam kararları) ayrı ayrı kaydedilir ve denetlenir.
  Çalıştırılan komut onaylananla **birebir** aynı olmalıdır; değişmişse (ör. DNS yanıtı değişti)
  görev çalışmaz ve yeniden onaya döner.
- Etkileşimli modda tuşlar arayüz dilini izler: Türkçede `e` (evet), `t` (bu adımın tüm
  öğeleri), `h` (hayır), `s` (sonra); İngilizcede `y`, `a`, `n`, `l`. Enter "hayır"dır; geçersiz
  bir yanıtta (öteki dilin tuşu dahil) istem yeniden sorulur.
  "Tümü" yalnızca hiç başlamamış öğeleri kapsar ve devam ettirmede hatırlanır.
- **MÜDAHALECİ** adımlar tanımdan bağımsız her zaman tek tek, yazılı güçlü onay ister; "tümü" ve
  `--yes` bunları geçemez.
- Etkileşimsiz modda (`--non-interactive`, TTY yok veya `--json`) onay gereken görevde çalışma
  durur (çıkış kodu 6):

```bash
orbis workflow approve R-0001 dirs --all        # adımın onay bekleyen tüm öğeleri, sonra sürer
orbis workflow approve R-0001 'dirs[10.10.10.5:tcp/80]'
orbis workflow decline R-0001 dirs --all        # DECLINED: asla yeniden denenmez
```

## Sınırlar

- Aynı anda en fazla 3 araç süreci (`orbis config set workflow.max_parallel N`); workflow'un
  `settings.max_parallel` değeri bunu yalnızca daraltabilir.
- Aynı hosta aynı anda en fazla bir tarama. (CIDR hedefiyle o aralıktaki tek bir IP'nin
  çakışması tespit edilmez.)
- Araç hızları profillerden gelir (ör. Nmap `--max-rate`, FFUF `-rate`).

## Hatalar ve yeniden deneme

- `on_failure: stop` → bağımlı adımlar `BLOCKED`; `continue` → bağımlılar sürer. Bağımsız dallar
  her durumda devam eder.
- Yalnızca `TIMEOUT` ve adaptörün geçici saydığı çıkış kodları (`TRANSIENT_EXIT`) üstel beklemeyle
  yeniden denenir. `REJECTED` (kapsam/doğrulama) ve `DECLINED` asla. Her deneme ayrı bir tarama
  kaydıdır; ham çıktı korunur.
- Etkileşimli modda son başarısızlıkta sorulur: `y` yeniden dene, `a` atla, `d` workflow'u durdur,
  Enter → `on_failure` politikası.

## Devam ettirme ve iptal

- Durum her geçişte veritabanına ve `workflows/runs/<R-xxxx>/state.json`'a yazılır; çalışma,
  başladığı andaki workflow dosyasının kopyasıyla sürer.
- Süreç çökerse: `orbis workflow resume R-0001`. Tamamlanan görevler tekrar çalışmaz; yarım kalan
  görev `INTERRUPTED` olur, geride kalan araç süreci (komut satırı doğrulanarak) sonlandırılır ve
  görev ancak yeniden onayla çalışır.
- Ctrl+C veya başka terminalden `orbis workflow cancel R-0001`: çalışan araçlar süreç gruplarıyla
  birlikte sonlandırılır, çalışma `CANCELLED` olur.

## Çıkış kodları

Tüm komutlarda ortak tablo (spec 6.3): [cli.md](cli.md#çıkış-kodları). Workflow için:

| Kod | Anlam |
|---|---|
| 0 | Tamamlandı |
| 1 | Başarısız görev var veya workflow doğrulanamadı |
| 2 | Kullanım hatası (ör. geçersiz `--input`) |
| 3 | Kapsam dışı girdi (çalışma başlamadı) / `--dry-run`'da reddedilecek adım |
| 4 | İptal edildi (Ctrl+C, `workflow cancel`, başlatma onayı reddedildi) |
| 6 | Onay bekliyor (`workflow approve` ile sürer) |

v0.4.0'da onay bekliyor `5`, iptal `130` idi; v0.5.0'da spec 6.3'e hizalandı (kırıcı değişiklik).
