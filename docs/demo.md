# Uçtan uca demolar

Beş kayıt: **v0.3.0** kapsam farkında diff (aşağıda), **v0.4.0** aynı keşfin
[workflow ile](#v040-aynı-keşif-bir-workflow-ile) yürütülmesi, **v0.5.0** aynı keşfin
[TUI'den yalnızca klavyeyle](#v050-aynı-keşif-tuiden-yalnızca-klavyeyle) yürütülmesi,
**v0.6.0** [plugin ekosistemi](#v060-plugin-ekosistemi-rehber--kendi-pluginin--topluluk-adaptörü--lab):
rehberle kendi plugin'ini yazmak, uyumsuz `plugin_api`, topluluk adaptörüyle lab taraması ve
**v1.0.0rc3** [İngilizce arayüzle](#v100rc3-deep-profili-nse-reddi-korelasyon-seviye-3-replay-i̇ngilizce-arayüz)
deep profili, ham argümanda NSE reddi, korelasyon Seviye 3 ve replay.

# v0.3.0: kapsam farkında diff

Bu belge, `lab/` laboratuvarına karşı **gerçek araçlarla** (Nmap 7.993, WhatWeb 0.6.4,
FFUF 2.1.0) yapılmış bir çalışmanın kaydıdır. Çıktılar düzenlenmemiştir; yalnızca yerel
yollar `<workspace>` / `<ORBIS_HOME>` ile değiştirilmiş, tarama süreleri `…` ile kısaltılmış
ve uzun önizleme kutuları kırpılmıştır. Tarih: 2026-12-07.

Senaryonun amacı Bölüm 9'daki kuralı gerçek araçlarla göstermek: **bir şey yalnızca yeni
çalışma onu gerçekten kapsadıysa ve bulamadıysa `REMOVED` olur**; kapsanmayan her şey
`UNVERIFIED`'dır.

> Lab yalnızca `127.0.0.1:18080` (nginx) ve `127.0.0.1:12222` (OpenSSH) portlarını açar.
> Demo, laboratuvarın bir kopyası üzerinde çalıştırıldı (değişiklik adımı depodaki `lab/`
> dosyalarına dokunmaz). Bu senaryoda DNS servisi gerekmediği için başlatılmadı.

## 0. Laboratuvar

```bash
lab/gen-certs.sh && docker compose -p orbis-demo -f lab/docker-compose.yml up -d --wait
```

## 1. Workspace, kapsam ve kapsamın koruması

```text
$ orbis --version
orbis 0.3.0
[exit 0]

$ orbis init demo --accept-terms
╭───────────────────────────────────────────── Sorumlu kullanım ─────────────────────────────────────────────╮
│ orbis yalnızca yetkili hedeflerde (kendi sistemleriniz, yazılı izinli testler, laboratuvar ve CTF          │
│ ortamları) kullanılmalıdır.                                                                                │
│ Kapsam yöneticisi bir korkuluktur; yasal izin belgesi değildir. Yetkisiz tarama birçok ülkede (Türkiye'de  │
│ TCK md. 243-245) suçtur.                                                                                   │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
✔ Workspace oluşturuldu: demo
  Konum: <ORBIS_HOME>/workspaces/demo
  Sonraki adım: orbis scope add <hedef>
[exit 0]

$ orbis scope add 127.0.0.1 --tests active-discovery,active-web
✔ r1: include ip 127.0.0.1  [active-discovery, active-web]
[exit 0]

$ orbis scope add 12222,18080 --kind port
✔ r2: include port 12222,18080  [passive, active-discovery, active-web, intrusive]
[exit 0]

$ orbis scan services 127.0.0.1 --profile fast --dry-run
╭──────────────────────────────────────── Komut önizlemesi (dry-run) ────────────────────────────────────────╮
│ nmap -sV --version-light --top-ports 100 -T4 --max-rate 500 -oX                                            │
│ <workspace>/scans/0001/raw.xml --stats-every 10s -- 127.0.0.1                                               │
│                                                                                                            │
│ Araç         nmap 7.993                                                                                    │
│ Profil       fast                                                                                          │
│ Risk         AKTİF-HAFİF (active-light)                                                                    │
│ Test türü    active-discovery                                                                              │
│ Zaman aşımı  900 sn                                                                                        │
│ Root         gerekmez ✔                                                                                    │
│                                                                                                            │
│  Hedef      Kapsam        Kural / neden                                                                    │
│  127.0.0.1  ✖ reddedildi  port-restricted-scope-requires-explicit-ports                                    │
│                                                                                                            │
│  Parametre                     Açıklama                                                                    │
│  -sV                           Servis/sürüm tespiti: açık portlarda çalışan yazılımı ve sürümünü           │
│                                belirler.                                                                   │
│  --version-light               Hafif sürüm tespiti (yoğunluk 2): daha hızlı, daha az kesin.                │
│  --top-ports 100               En yaygın N portu tarar (nmap-services frekans tablosuna göre).             │
│  -T4                           Zamanlama şablonu 4 (agresif): daha kısa zaman aşımları ve paralellik.      │
│  --max-rate 500                Saniyede gönderilecek azami paket sayısı.                                   │
│  -oX <workspace>/…             XML çıktısını belirtilen dosyaya yazar (platform tarafından eklenir).       │
│  --stats-every 10s             Belirtilen aralıkla ilerleme durumu yazdırır (platform tarafından           │
│                                eklenir).                                                                   │
│  --                            Seçenek sonu: sonraki değerler yalnızca hedeftir                            │
│  127.0.0.1                     Hedef (kapsam kontrolünden geçti)                                           │
│                                                                                                            │
│ Kapsama (coverage): service_version=top:100, tcp_ports=top:100                                             │
│ ✖ Reddedildi: 127.0.0.1: port-restricted-scope-requires-explicit-ports                                     │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
[exit 3]


```

Son komut bilinçli olarak reddedildi: kapsamda port kuralı varken `fast` profilinin
varsayılanı olan "en yaygın 100 port" taraması, `127.0.0.1` üzerindeki lab dışı servislere de
dokunurdu. orbis bunu çalıştırmadan reddeder (çıkış kodu 3); portlar açıkça verilmelidir.

## 2. İlk çalışma (standard): Nmap → WhatWeb → FFUF

Önizleme, çalıştırılacak komutun birebir aynısını, kapsam kararını ve kaydedilecek
coverage'ı gösterir:

```text
$ orbis scan services 127.0.0.1 --ports 12222,18080 --yes
╭───────────────────────────────────────────── Komut önizlemesi ─────────────────────────────────────────────╮
│ nmap -sV --max-rate 300 -p 12222,18080 -oX                                                                 │
│ <workspace>/scans/0001/raw.xml --stats-every 10s -- 127.0.0.1                                               │
│                                                                                                            │
│ Araç         nmap 7.993                                                                                    │
│ Profil       standard                                                                                      │
│ Risk         AKTİF-HAFİF (active-light)                                                                    │
│ Test türü    active-discovery                                                                              │
│ Zaman aşımı  900 sn                                                                                        │
│ Root         gerekmez ✔                                                                                    │
│ Tarama       0001                                                                                          │
│                                                                                                            │
│  Hedef      Kapsam    Kural / neden                                                                        │
│  127.0.0.1  ✔ izinli  include:r1                                                                           │
│                                                                                                            │
│  Parametre                     Açıklama                                                                    │
│  -sV                           Servis/sürüm tespiti: açık portlarda çalışan yazılımı ve sürümünü           │
│                                belirler.                                                                   │
│  --max-rate 300                Saniyede gönderilecek azami paket sayısı.                                   │
│  -p 12222,18080                Taranacak portları açıkça belirtir (ör. 22,80,8000-8100).                   │
│  -oX <workspace>/…             XML çıktısını belirtilen dosyaya yazar (platform tarafından eklenir).       │
│  --stats-every 10s             Belirtilen aralıkla ilerleme durumu yazdırır (platform tarafından           │
│                                eklenir).                                                                   │
│  --                            Seçenek sonu: sonraki değerler yalnızca hedeftir                            │
│  127.0.0.1                     Hedef (kapsam kontrolünden geçti)                                           │
│                                                                                                            │
│ Kapsama (coverage): service_version=ports:12222,18080, tcp_ports=ports:12222,18080                         │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
Tarama 0001: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 5
  Envanter: +1 host, +2 servis

Önerilen sonraki adımlar:
  [1] whatweb (standard) → http://127.0.0.1:18080/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  [2] ffuf (standard) → http://127.0.0.1:18080/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  Önizlemek için: orbis suggest run <numara>
[exit 0]
```

```text
$ orbis scan web http://127.0.0.1:18080/ --yes
Tarama 0002: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 2
  Envanter: +0 host, +0 servis, +1 endpoint, +1 teknoloji

Önerilen sonraki adımlar:
  [1] ffuf (standard) → http://127.0.0.1:18080/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  Önizlemek için: orbis suggest run <numara>
```

```text
$ orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt --yes
Tarama 0003: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 6
  Envanter: +0 host, +0 servis, +6 endpoint
```

Tek varlık ağacı; her bilginin kaynağı (tarama, araç, ham dosya, dosya içindeki konum) ve
kural dosyasından türetilen bulgular:

```text
$ orbis assets show 127.0.0.1
127.0.0.1  localhost
├── İlk: 2026-12-07 12:09  Son: 2026-12-07 12:09
├── 12222/tcp ssh  OpenSSH 10.3
│   └── kaynak: tarama 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[1])
└── 18080/tcp http  nginx 1.27.5
    ├── ◆ F-0001 info · Sunucu yazılımı sürümünü açıklıyor  (firm, open)
    ├── 200 /  [nginx 1.27.5]
    ├── 301 /admin
    │   └── ◆ F-0002 info · Yönetim paneli erişilebilir  (tentative, open)
    ├── 301 /assets
    ├── 301 /backup
    │   └── ◆ F-0003 info · Yedek dizini veya dosyası erişilebilir  (tentative, open)
    ├── 200 /index.html
    ├── 200 /robots.txt
    ├── 301 /uploads
    ├── kaynak: tarama 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[2])
    ├── kaynak: tarama 0002 · whatweb · whatweb_json@1 · scans/0002/raw.json (/0)
    └── kaynak: tarama 0003 · ffuf · ffuf_json@1 · scans/0003/raw.json (6 kayıt)
[exit 0]
```

## 3. Laboratuvarda değişiklik

```text
$ docker compose -p orbis-demo stop ssh
 Container orbis-demo-ssh-1 Stopped 
$ rm -r web-static/admin
$ mkdir web-static/secret && echo "<h1>secret</h1>" > web-static/secret/index.html
$ yes "Disallow: /private/" | head -40 >> web-static/robots.txt
```

## 4. İkinci çalışma — Nmap **daha dar** (fast, yalnızca 18080), WhatWeb ve FFUF aynı

```text
$ orbis scan services 127.0.0.1 --profile fast --ports 18080 --yes
Tarama 0004: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 4
  Envanter: +0 host, +0 servis
```

```text
$ orbis scan web http://127.0.0.1:18080/ --yes
Tarama 0005: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 2
  Envanter: +0 host, +0 servis, +0 endpoint, +0 teknoloji
```

```text
$ orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt --yes
Tarama 0006: COMPLETED
  Süre: … sn
  Ayrıştırma: OK
  Gözlem: 6
  Envanter: +0 host, +0 servis, +1 endpoint
```

## 5. `orbis diff --last 2`

`--last 2`, her (araç, hedef) çifti için en son tarama ile bir öncekini eşler:
0001+0002+0003 → 0004+0005+0006.

```text
$ orbis diff --last 2
Karşılaştırma: tarama 0001+0002+0003 → 0004+0005+0006
Kapsanan kontroller: host_discovery (her ikisi), service_version (her ikisi), tcp_ports (her ikisi), web_paths
(her ikisi), web_tech (her ikisi)
  STATÜ         VARLIK                               AYRINTI                                               
  NEW           http://127.0.0.1:18080/secret        301                                                   
  CHANGED       http://127.0.0.1:18080/robots.txt    content_length: 51 → 851                              
  REMOVED       http://127.0.0.1:18080/admin         (aynı wordlist ile kontrol edildi, bulunamadı)        
  UNVERIFIED    127.0.0.1  tcp/12222                 (yeni çalışma bu portu tamamlanmış olarak kapsamadı)  
  UNCHANGED     http://127.0.0.1:18080/              200                                                   
  UNCHANGED     http://127.0.0.1:18080/assets        301                                                   
  UNCHANGED     http://127.0.0.1:18080/backup        301                                                   
  UNCHANGED     http://127.0.0.1:18080/index.html    200                                                   
  UNCHANGED     http://127.0.0.1:18080/uploads       301                                                   
  UNCHANGED     127.0.0.1                            up                                                    
  UNCHANGED     127.0.0.1  tcp/18080                 http — nginx 1.27.5                                   
  UNCHANGED     http://127.0.0.1:18080/  [nginx]     1.27.5                                                
Özet: 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan, 8 değişmeyen
Doğrulanamadı: yeni çalışma bu varlıkları tamamlanmış olarak kapsamadı (dar port aralığı, farklı wordlist, 
zaman aşımı veya erişilemeyen host).
```

Beklenen ve gözlenen aynı:

| Varlık | Gerçek durum | Sonuç | Neden |
|---|---|---|---|
| `/secret` | eklendi | `NEW` | aynı wordlist eski çalışmada da denendi, yoktu |
| `/robots.txt` | 51 → 851 bayt | `CHANGED` | boyut farkı ±%10 toleransın dışında |
| `/admin` | silindi | `REMOVED` | yeni çalışma aynı wordlist ile **kapsadı** ve bulamadı |
| `tcp/12222` | SSH durduruldu | `UNVERIFIED` | dar Nmap taraması 12222'yi **kapsamadı**; "kaldırıldı" demek yanlış olurdu |

## 6. Rapor

```text
$ orbis report generate --format markdown --name demo-rapor
✔ Rapor: <workspace>/reports/demo-rapor.md
  SHA-256: 74e427c4192de7160df53be22462f1c27abf11514bfd5a6cdb8bff178af68146
```

Rapordan bölümler (değiştirilmeden):

#### 1. Özet

| Ölçüt | Değer |
|---|---|
| Host | 1 |
| Açık servis | 2 |
| Endpoint | 8 |
| Teknoloji | 1 |
| Tarama | 6 |
| Bulgu | 3 (3 info) |
| Önceki çalışmaya göre değişiklik | 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan |

#### 2. Varlıklar

##### 127.0.0.1 (localhost)

| Servis | Ürün / Sürüm | Kaynaklar | İlk görülme |
|---|---|---|---|
| tcp/12222 ssh ⚠ son çalışmada UNVERIFIED | OpenSSH 10.3 | nmap (\#0001) | 2026-12-07 12:09 UTC |
| tcp/18080 http | nginx 1.27.5 | nmap (\#0001, \#0004), whatweb (\#0002, \#0005), ffuf (\#0003, \#0006) | 2026-12-07 12:09 UTC |

**tcp/18080 endpoint'leri**

| URL | Durum | Boyut | Başlık | Teknolojiler |
|---|---|---|---|---|
| http://127.0.0.1:18080/ | 200 | — | — | nginx 1.27.5 |
| http://127.0.0.1:18080/admin ⚠ son çalışmada REMOVED | 301 | 169 | — | — |
| http://127.0.0.1:18080/assets | 301 | 169 | — | — |
| http://127.0.0.1:18080/backup | 301 | 169 | — | — |
| http://127.0.0.1:18080/index.html | 200 | 181 | — | — |
| http://127.0.0.1:18080/robots.txt | 200 | 851 | — | — |
| http://127.0.0.1:18080/secret | 301 | 169 | — | — |
| http://127.0.0.1:18080/uploads | 301 | 169 | — | — |

#### 4. Değişiklikler (tarama 0001+0002+0003 → 0004+0005+0006)

*Kapsam farkında karşılaştırma: yeni çalışmanın kapsamadığı hiçbir şey REMOVED sayılmaz; kapsanmayanlar UNVERIFIED'dır.*

| Statü | Varlık | Ayrıntı |
|---|---|---|
| NEW | http://127.0.0.1:18080/secret | 301 |
| CHANGED | http://127.0.0.1:18080/robots.txt | content\_length: 51 → 851 |
| REMOVED | http://127.0.0.1:18080/admin | (aynı wordlist ile kontrol edildi, bulunamadı) |
| UNVERIFIED | 127.0.0.1  tcp/12222 | (yeni çalışma bu portu tamamlanmış olarak kapsamadı) |

Bulgu ve kanıt bağlantısı örneği (her bulgu → gözlem → ham dosya + dosya içindeki konum → komut):

##### F-0002 · info · Yönetim paneli erişilebilir


- **Konum:** http://127.0.0.1:18080/admin
- **Güven:** tentative
- **Durum:** open
- **Kanıt:** `scans/0003/raw.json` (/results/0) — ffuf, tarama 0003; komut: `ffuf -u http://127.0.0.1:18080/FUZZ -w ~/Projects/orbis/lab/wordlist-small.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403 -of json -o '<workspace>/scans/0003/raw.json' -noninteractive`
- **Açıklama:** Yönetim arayüzüne benzeyen bir yol yanıt veriyor. Erişimin kimlik doğrulamayla korunup korunmadığı elle doğrulanmalı.

Tarama tablosu (rapor Ek'i; `-p 18080` dar ikinci taramayı açıkça gösterir):

| # | Zaman | Araç | Komut | Durum |
|---|---|---|---|---|
| 0001 | 2026-12-07 12:09 UTC | nmap 7.993 | `nmap -sV --max-rate 300 -p 12222,18080 -oX '<workspace>/scans/0001/raw.xml' --stats-every 10s -- 127.0.0.1` | COMPLETED / parse OK |
| 0002 | 2026-12-07 12:09 UTC | whatweb 0.6.4 | `whatweb -a 1 '--log-json=<workspace>/scans/0002/raw.json' --color=never --no-errors --follow-redirect=never -- http://127.0.0.1:18080/` | COMPLETED / parse OK |
| 0003 | 2026-12-07 12:09 UTC | ffuf 2.1.0 | `ffuf -u http://127.0.0.1:18080/FUZZ -w ~/Projects/orbis/lab/wordlist-small.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403 -of json -o '<workspace>/scans/0003/raw.json' -noninteractive` | COMPLETED / parse OK |
| 0004 | 2026-12-07 12:09 UTC | nmap 7.993 | `nmap -sV --version-light -T4 --max-rate 500 -p 18080 -oX '<workspace>/scans/0004/raw.xml' --stats-every 10s -- 127.0.0.1` | COMPLETED / parse OK |
| 0005 | 2026-12-07 12:09 UTC | whatweb 0.6.4 | `whatweb -a 1 '--log-json=<workspace>/scans/0005/raw.json' --color=never --no-errors --follow-redirect=never -- http://127.0.0.1:18080/` | COMPLETED / parse OK |
| 0006 | 2026-12-07 12:09 UTC | ffuf 2.1.0 | `ffuf -u http://127.0.0.1:18080/FUZZ -w ~/Projects/orbis/lab/wordlist-small.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403 -of json -o '<workspace>/scans/0006/raw.json' -noninteractive` | COMPLETED / parse OK |


## 7. Ek: kapsanınca kaldırma gerçekten görülür

Aynı portlarla (12222, 18080) üçüncü bir Nmap taraması, SSH'nin durumunu artık doğrulayabilir.
Port kapalı olduğu için Nmap bunu açıkça `closed` raporlar; orbis bunu açık kanıtlı bir durum
değişikliği olarak gösterir:

```text
$ orbis diff 0001 0007 --type service
Karşılaştırma: tarama 0001 → 0007
Kapsanan kontroller: host_discovery (her ikisi), service_version (her ikisi), tcp_ports (her ikisi)
  STATÜ        VARLIK                  AYRINTI                                                                
  CHANGED      127.0.0.1  tcp/12222    state: open → closed; name: ssh → None; product: OpenSSH → None;       
                                       version: 10.3 → None                                                   
  UNCHANGED    127.0.0.1  tcp/18080    http — nginx 1.27.5                                                    
Özet: 1 değişen, 2 değişmeyen
```

## Bu demoda bulunan ve düzeltilen hatalar

Demo ilk çalıştırıldığında beklenmeyen dört sonuç çıktı; hepsi düzeltildi ve teste çevrildi
(PR #9):

1. `diff --last 2` son iki *taramayı* karşılaştırıyordu (WhatWeb ↔ FFUF). Artık araç+hedef
   bazında çalışma eşler (`test_last_runs_pairs_same_tool_and_targets`).
2. Raporda diff bölümü yoktu; `--format markdown` reddediliyordu
   (`test_report_changes_section`).
3. Rapor tabloları silinmiş `/admin`'i ve durdurulmuş SSH'yi işaretsiz gösteriyordu;
   değişiklikler bölümüyle çelişiyordu (`test_report_marks_stale_inventory`).
4. Rapordaki komutlar ev dizinini (kullanıcı adını) içeriyordu; artık `~/…`
   (`test_report_commands_hide_home_directory`).

---

# v0.4.0: aynı keşif bir workflow ile

Aynı laboratuvar, bu kez elle sırayla çalıştırılan komutlar yerine paketle gelen
`web-recon-basic` şablonuyla (Ek D) yürütüldü. Gerçek Nmap 7.993, WhatWeb 0.6.4 ve FFUF 2.1.0;
yalnızca lab hedefleri (`127.0.0.1`, portlar `12222` ve `18080`). Tarih: 2026-12-10.

## W1. Kurulum ve şablonlar

```text
$ orbis --version
orbis 0.4.0
[exit 0]
$ orbis scope add 127.0.0.1 --tests active-discovery,active-web
✔ r1: include ip 127.0.0.1  [active-discovery, active-web]
$ orbis scope add 12222,18080 --kind port
✔ r2: include port 12222,18080  [passive, active-discovery, active-web, intrusive]
$ orbis config set wordlists.web.standard lab/wordlist-small.txt
✔ wordlists.web.standard = lab/wordlist-small.txt
$ orbis workflow list
  ŞABLON             AD                 ADIM    ZORUNLU GİRDİ    AÇIKLAMA                                     
  dns-recon          DNS keşfi          2       name             Bir alan adını yapılandırılmış çözücüyle     
                                                                 çözümler, ad → IP bağlantılarını ve CNAME    
                                                                 zincirlerini kaydeder, wildcard DNS'i        
                                                                 işaretler ve rapor üretir. Tarama yapmaz.    
  quick-inventory    Hızlı envanter     2       target           Hedefte servis ve sürüm keşfi yapar,         
                                                                 sonuçları envantere işler ve kanıt           
                                                                 bağlantılı bir rapor üretir. Web keşfi veya  
                                                                 dizin taraması yapmaz.                       
  web-recon-basic    Temel web keşfi    5       target           Hedefte servis keşfi yapar, açık HTTP        
                                                                 servislerini seçer, her biri için teknoloji  
                                                                 tespiti ve (onaylı) dizin keşfi çalıştırır,  
                                                                 sonunda rapor üretir.                        
Örnek: orbis workflow show web-recon-basic -i target=10.10.10.5
```

## W2. Çalıştırmadan önce: risk özeti ve kuru çalıştırma

`show`, Ek D'deki çalıştırma öncesi özeti verir; `--dry-run` girdilerden belirlenebilen adımları
gerçek önizleme yoluyla gösterir. İkisi de hiçbir şey başlatmaz:

```text
$ orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080 --dry-run
Workflow: Temel web keşfi (web-recon-basic v1)
Adımlar: 5   En yüksek risk: AKTİF   Gerekli test türleri: active-discovery, active-web
Onay gerektiren adımlar: dirs (her çalıştırmada, her http_services öğesi için)
Kapsam kontrolü: ✔ 127.0.0.1 [active-discovery] (r1)
  ADIM             ARAÇ              RİSK           ONAY                ÇOĞALTMA                 
  services         nmap              AKTİF-HAFİF    onaysız             —                        
  http_services    builtin/select    —              onaysız             —                        
  tech             whatweb           AKTİF-HAFİF    onaysız             her http_services öğesi  
  dirs             ffuf              AKTİF          her çalıştırmada    her http_services öğesi  
  report           builtin/report    —              onaysız             —                        
Uyarılar
  E7016 steps.dirs.with.profile: risk varsayılan profil 'standard' ile hesaplandı; başka profil verilirse 
değişebilir
Kuru çalıştırma — çalışma oluşmadı, hiçbir süreç başlamadı:
  services · AKTİF-HAFİF
    nmap -sV --max-rate 300 -p 12222,18080 -oX <workdir>/raw.xml --stats-every 10s -- 127.0.0.1
    kapsam: ✔ 127.0.0.1 (include:r1)
  http_services (builtin/select): builtin: çalışma anında
  tech (whatweb): her http_services öğesi için, çalışma anında
  dirs (ffuf): her http_services öğesi için, çalışma anında
  report (builtin/report): builtin: çalışma anında
```

## W3. Çalıştırma: onay kapısında durur

Etkileşimsiz modda Nmap ve WhatWeb (AKTİF-HAFİF) onaysız çalışır; FFUF (AKTİF) onay ister ve
**başlatılmaz**. Çalışma `PAUSED` olur, çıkış kodu 5 (v0.4.0 kaydı; v0.5.0'dan itibaren 6):

```text
$ orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080 --yes --non-interactive
…
Çalışma R-0001 (web-recon-basic v1): PAUSED
  onay bekleniyor
  GÖREV                        DURUM                DENEME    TARAMA    AYRINTI        
  services                     COMPLETED            1         0001                     
  http_services                COMPLETED            1         —                        
  report                       WAITING_DEPS         0         —                        
  tech[127.0.0.1:tcp/18080]    COMPLETED            1         0002                     
  dirs[127.0.0.1:tcp/18080]    AWAITING_APPROVAL    0         —         onay bekliyor  
Onay için: orbis workflow approve R-0001 <görev|adım> [--all]
[exit 5]
```

## W4. Onay ve tamamlanma

```text
$ orbis workflow approve R-0001 dirs --all --non-interactive
✔ Onaylandı: dirs[127.0.0.1:tcp/18080]
  dirs[127.0.0.1:tcp/18080]: RUNNING
  dirs[127.0.0.1:tcp/18080]: COMPLETED
  report: RUNNING
  report: COMPLETED
Çalışma R-0001 (web-recon-basic v1): COMPLETED
  GÖREV                        DURUM        DENEME    TARAMA    AYRINTI  
  services                     COMPLETED    1         0001               
  http_services                COMPLETED    1         —                  
  report                       COMPLETED    1         —                  
  tech[127.0.0.1:tcp/18080]    COMPLETED    1         0002               
  dirs[127.0.0.1:tcp/18080]    COMPLETED    1         0003
[exit 0]

$ orbis workflow history
  ÇALIŞMA    WORKFLOW              DURUM        BAŞLANGIÇ           SÜRE     GÖREVLER     
  R-0001     web-recon-basic v1    COMPLETED    2026-12-09 23:40    17 sn    5 completed
```

## W5. Tek varlık ağacı

Aynı servis üç aracın kaynağıyla; bulgular endpoint'lerin altında:

```text
$ orbis assets show 127.0.0.1
127.0.0.1  localhost
├── İlk: 2026-12-09 23:40  Son: 2026-12-09 23:41
├── 12222/tcp ssh  OpenSSH 10.3
│   └── kaynak: tarama 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[1])
└── 18080/tcp http  nginx 1.27.5
    ├── ◆ F-0001 info · Sunucu yazılımı sürümünü açıklıyor  (firm, open)
    ├── 200 /  [nginx 1.27.5]
    ├── 301 /admin
    │   └── ◆ F-0002 info · Yönetim paneli erişilebilir  (tentative, open)
    ├── 301 /assets
    ├── 301 /backup
    │   └── ◆ F-0003 info · Yedek dizini veya dosyası erişilebilir  (tentative, open)
    ├── 200 /index.html
    ├── 200 /robots.txt
    ├── 301 /uploads
    ├── kaynak: tarama 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[2])
    ├── kaynak: tarama 0002 · whatweb · whatweb_json@1 · scans/0002/raw.json (/0)
    └── kaynak: tarama 0003 · ffuf · ffuf_json@1 · scans/0003/raw.json (6 kayıt)
```

## W6. Rapor (workflow özetiyle)

`builtin/report` adımının ürettiği raporun başı (değiştirilmeden):

#### 1. Özet

| Ölçüt | Değer |
|---|---|
| Host | 1 |
| Açık servis | 2 |
| Endpoint | 7 |
| Teknoloji | 1 |
| Tarama | 3 |
| Bulgu | 3 (3 info) |
| Önceki çalışmaya göre değişiklik | — |

**Workflow çalışması:** R-0001 (web-recon-basic v1)

| Görev | Durum | Deneme | Tarama | Ayrıntı |
|---|---|---|---|---|
| services | COMPLETED | 1 | 0001 |  |
| http\_services | COMPLETED | 1 | — |  |
| tech\[127.0.0.1:tcp/18080\] | COMPLETED | 1 | 0002 |  |
| dirs\[127.0.0.1:tcp/18080\] | COMPLETED | 1 | 0003 |  |

## W7. Bu demoda bulunan ve düzeltilen hata

Kapsamda port kuralı varken `workflow show`/`run`, hedef girdisini adımın port listesi olmadan
kontrol ediyor ve gerçek önizleme izin verse bile reddediyordu; `workflow run` hiç başlamadan 3
ile çıkardı. Port listesi artık girdilerden yerleştirilip kapsam kontrolüne veriliyor
(`test_input_scope_check_uses_step_ports`). Yukarıdaki kayıt düzeltmeden sonra alındı.

# v0.5.0: aynı keşif TUI'den, yalnızca klavyeyle

Aynı laboratuvar, bu kez terminalde tek bir orbis komutu yazmadan `orbis tui` içinden ve
yalnızca klavyeyle yürütüldü (Faz 5 DoD 1 ve DoD 4). Tuşlar Textual Pilot ile gönderildi;
fare olayı yok. Gerçek Nmap 7.993, WhatWeb 0.6.4, FFUF 2.1.0; yalnızca lab hedefleri
(`127.0.0.1`, portlar `12222` ve `18080`). Tarih: 2026-12-12. Ekran görüntüleri çizilen
ekranın kendisidir (Türkçe arayüz).

## T1. Workspace ve kapsam

`g` (Settings) → `n`: yeni workspace. Yetkili kullanım beyanı işaretlenmeden form gönderilmez.
Ardından `p` (Scope) → `n` ile iki kural: `127.0.0.1` ve port listesi `12222,18080`.

![Yeni workspace](images/demo-v05-01-workspace.png)

## T2. Tarama: önizleme ve onay

`s` (Scans) → `n`: hedef `127.0.0.1`, portlar `12222,18080`. Önizleme CLI ile aynıdır: araç ve
sürüm, risk, kapsam kararı, maskelenmiş ve kısaltılmış komut, her parametrenin açıklaması.
`y` ile onaylanır; reddetmek (`n`) audit log'a yazılır.

![Önizleme](images/demo-v05-04-nmap-preview.png)

Canlı çıktı ve ilerleme `scan.output_line` / `scan.progress` olaylarından gelir; `c` aracı
süreç grubuyla iptal eder.

![Canlı çıktı](images/demo-v05-04-nmap-run.png)

## T3. Öneriler

`d` (Dashboard): öneri motoru WhatWeb ve FFUF önerir; `Enter` → önizleme → `y`. İki öneri de
çalıştırıldı:

```text
0001 nmap    127.0.0.1                COMPLETED parse=OK
0002 whatweb http://127.0.0.1:18080/  COMPLETED parse=OK
0003 ffuf    http://127.0.0.1:18080/  COMPLETED parse=OK
```

![Dashboard](images/demo-v05-05-dashboard.png)

## T4. Varlıklar ve zaman çizelgesi

`a` (Assets): tek ağaç; `●` kapsam içi, `⚠ n` açık bulgu. Ayrıntı panelinde servisler,
kaynaklar ve zaman çizelgesi.

![Varlıklar](images/demo-v05-07-assets.png)

## T5. Bulguyu işaretle, rapor üret

`f` (Findings) → `/admin` bulgusunda `Enter`: durum `false_positive`, gerekçe zorunlu. Ardından
`r` (Reports) → `n` → `ctrl+s`: HTML rapor.

![Bulgu durumu](images/demo-v05-08-finding-status.png)

```text
F-0001  open            http://127.0.0.1:18080/#nginx
F-0002  false_positive  http://127.0.0.1:18080/admin     (gerekçe: lab paneli, bilerek açık)
F-0003  open            http://127.0.0.1:18080/backup
reports/rapor-20261212T195809Z.html
```

Üretilen rapor: [examples/tui-demo-report.html](examples/tui-demo-report.html). Tarayıcıda
açıldı: betik 0, yüklenen kaynak 0, CSP `default-src 'none'; style-src 'unsafe-inline'; …`;
TUI'de girilen gerekçe bulgunun durumunda görünür. Kanıt bağlantıları göreli olduğundan bu
kopyada çalışmaz (raporun workspace içindeki aslında çalışır).

## T6. İngilizce arayüz, çıkış kodları, `--quiet`

Aynı workspace, CLI'dan (yalnızca kapsam kararı; hiçbir paket gönderilmez):

```text
$ orbis --version
orbis 0.5.0

$ ORBIS_LANG=en orbis -w demo-v05 scope check 127.0.0.1 --ports 18080
✔ ALLOWED
  Target:    127.0.0.1
  Test type: active-discovery
  Reason:    include:r1
exit 0

$ ORBIS_LANG=en orbis -w demo-v05 scope check 127.0.0.1
✖ DENIED
  Target:    127.0.0.1
  Test type: active-discovery
  Reason:    port-restricted-scope-requires-explicit-ports
exit 3

$ ORBIS_LANG=en orbis -w yok scope list
✖ E1004  Workspace not found: yok
  Details: orbis kb error E1004
exit 2

$ orbis -w demo-v05 --quiet report generate -f json
exit 0                          # stdout boş; rapor yazıldı
```

Port kuralı varken portsuz kapsam kontrolü reddedilir (3): aynı makinedeki lab dışı servislere
dokunulmaz. Çıkış kodları spec 6.3'e göre ([cli.md](cli.md#çıkış-kodları)).

## T7. Bu demoda bulunan ve düzeltilen hata

Yok (sürüm demosu). Faz 5 dallarında ekran görüntülerinden bulunan hatalar ilgili PR'larda ve
CHANGELOG'da: önizlemede yerel workspace yolu (`-oX` açıklaması), kapsam kuralı değişince
güncellenmeyen kapsam durumları, sekme etiketlerinin markup sanılması, tablo genişlikleri.

# v0.6.0: plugin ekosistemi (rehber → kendi plugin'in → topluluk adaptörü → lab)

Tarih: 2026-12-15. Ortam: Linux, Python 3.14, **temiz bir sanal ortama yalnızca orbis
wheel'i** (`orbis_recon-0.6.0-py3-none-any.whl`) kuruldu, orbis kaynak ağacı içe aktarılmadı
(`HOME` ve `ORBIS_HOME` geçici). Lab: `docker compose -f lab/docker-compose.yml up -d web-static`
(yalnızca `127.0.0.1:18080`); demo sonunda durduruldu. Yollar `<orbis>`, `<demo>`,
`<çalışma>`, `<workspace>` ile kısaltıldı. Komutlar ve çıktılar olduğu gibi.

## P0. Wheel'den gelen orbis

```text
0.6.0 <demo>/venv/lib/python3.14/site-packages/orbis/__init__.py
```

## P1. Rehberi izleyerek: şablon → adlandır → doğrula → test → onayla → tara

[docs/plugin-guide/01-baslangic.md](plugin-guide/01-baslangic.md) adımları. Plugin onaydan önce
`⏸ onay bekliyor` (kodu içe aktarılmadı); `orbis plugin test . --verified` 14 kuralın hepsi.
Tarama şablonun **sahte aracıyla** (ağa çıkmaz) lab adresine.

```text
$ cp -r <orbis>/templates/plugin orbis-acmescan
[çıkış kodu: 0]

$ python rename.py acmescan
15 dosya güncellendi
[çıkış kodu: 0]

$ pip -q install --disable-pip-version-check -e .
[çıkış kodu: 0]

$ orbis plugin validate .
✔ pyproject.toml: acmescan = orbis_acmescan.adapter:AcmescanAdapter
✔ src/orbis_acmescan/manifest.yaml: acmescan 0.1.0 · plugin_api 1 · active-light · active-web
[çıkış kodu: 0]

$ orbis plugin test . --verified
✔ SDK001 entry point: acmescan
✔ SDK002 manifest: acmescan 0.1.0 · plugin_api 1
✔ SDK003 içe aktarımlar: yalnızca orbis.sdk
✔ SDK004 adaptör sözleşmesi: acmescan
✔ SDK005 saf build(): 2 profil, deterministik, yan etkisiz
✔ SDK006 shell yok: argv listesi, doğrudan araç
✔ SDK007 düşmanca hedef: 6 değer reddedildi
✔ SDK008 yasak bayraklar: 6 bayrak beyan edilmiş
✔ SDK009 hedef yeri: hedefler seçenek olarak yorumlanamaz
✔ SDK010 coverage: web_tech
✔ SDK011 KB girdileri: tüm seçenekler açıklanmış
✔ SDK012 parser: acmescan_jsonl@1 (plugin)
✔ SDK013 fixture: 3 fixture, araç sürümleri: 1.1.4, 1.2.0
✔ SDK014 golden: 3 fixture golden ile aynı
Sözleşme testleri geçti
[çıkış kodu: 0]

$ orbis init demo --accept-terms --advanced
╭───────────────────────────────────────────── Sorumlu kullanım ─────────────────────────────────────────────╮
│ orbis yalnızca yetkili hedeflerde (kendi sistemleriniz, yazılı izinli testler, laboratuvar ve CTF          │
│ ortamları) kullanılmalıdır.                                                                                │
│ Kapsam yöneticisi bir korkuluktur; yasal izin belgesi değildir. Yetkisiz tarama birçok ülkede (Türkiye'de  │
│ TCK md. 243-245) suçtur.                                                                                   │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
✔ Workspace oluşturuldu: demo
  Konum: <workspace>
  Sonraki adım: orbis scope add <hedef>
[çıkış kodu: 0]

$ orbis plugin list --no-health
┏━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━┓
┃ ID       ┃ Sürüm ┃ Kaynak                     ┃ Güven     ┃ plugin_api ┃ Sağlık ┃ Durum           ┃
┡━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━┩
│ nmap     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ ffuf     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ whatweb  │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ httpx    │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ gobuster │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ dnsx     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi      │
│ acmescan │ 0.1.0 │ entry_point:orbis-acmescan │ community │ —          │ —      │ ⏸ onay bekliyor │
└──────────┴───────┴────────────────────────────┴───────────┴────────────┴────────┴─────────────────┘
acmescan: Harici plugin; kodu onay verilmeden yüklenmez.
  → orbis plugin install orbis-acmescan
[çıkış kodu: 0]

$ orbis plugin install orbis-acmescan --yes
╭─────────────────────────────────────────────── Plugin onayı ───────────────────────────────────────────────╮
│ orbis-acmescan 0.1.0  ·  community Summary: acmescan adapter for orbis entry points: acmescan =            │
│ orbis_acmescan.adapter:AcmescanAdapter                                                                     │
│ İncelenmemiş üçüncü taraf kod (community). Plugin platformla aynı süreçte ve aynı yetkide çalışır:         │
│ dosyalarınızı okuyabilir, ağa çıkabilir, süreç başlatabilir. orbis bunu engellemez; yalnızca güvendiğiniz  │
│ paketleri onaylayın.                                                                                       │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
✔ yüklendi acmescan 0.1.0 (community)
  ⚠ İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur.
[çıkış kodu: 0]

$ orbis scope add 127.0.0.1 --tests active-web
✔ r1: include ip 127.0.0.1  [active-web]
[çıkış kodu: 0]

$ orbis scope add 18080 --kind port
✔ r2: include port 18080  [passive, active-discovery, active-web, intrusive]
[çıkış kodu: 0]

$ orbis scan run acmescan http://127.0.0.1:18080/ --yes --no-explain
╭───────────────────────────────────────────── Komut önizlemesi ─────────────────────────────────────────────╮
│ <çalışma>/orbis-acmescan/tests/fake_tool/acmescan -rate 10      │
│ -silent -json -o                                                                                           │
│ <workspace>/scans/0001/raw.jsonl --          │
│ http://127.0.0.1:18080/                                                                                    │
│                                                                                                            │
│ Araç         acmescan 1.2.0                                                                                │
│ Profil       standard                                                                                      │
│ Risk         AKTİF-HAFİF (active-light)                                                                    │
│ Test türü    active-web                                                                                    │
│ Zaman aşımı  300 sn                                                                                        │
│ Root         gerekmez ✔                                                                                    │
│ Tarama       0001                                                                                          │
│                                                                                                            │
│  Hedef                    Kapsam    Kural / neden                                                          │
│  http://127.0.0.1:18080/  ✔ izinli  include:r1                                                             │
│                                                                                                            │
│ Kapsama (coverage): web_tech=args:-rate -silent                                                            │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
Tarama 0001: COMPLETED
  Süre: 0.1 sn
  Ayrıştırma: OK
  Gözlem: 3
  Envanter: +1 host, +1 servis, +1 endpoint, +2 teknoloji

Önerilen sonraki adımlar:
  [1] ffuf (standard) → http://127.0.0.1:18080/
  Önizlemek için: orbis suggest run <numara>
[çıkış kodu: 0]
```

## P2. Uyumsuz `plugin_api`: açık hata kodu (E2005)

Aynı şablon, manifestte `plugin_api: "9"`. Kod çalıştırılmadan reddedilir, çıkış kodu 1, yön
(daha yeni bir orbis için) ve çözüm söylenir.

```text
$ cp -r <orbis>/templates/plugin orbis-eski
[çıkış kodu: 0]

$ orbis plugin validate orbis-eski
✔ pyproject.toml: mytool = orbis_mytool.adapter:MytoolAdapter
✖ E2005 orbis-eski/src/orbis_mytool/manifest.yaml: mytool: uyumsuz plugin_api '9'; bu platform 1 destekliyor.
  Plugin daha yeni bir orbis için yazılmış.
  orbis'i güncelleyin veya plugin'in bu orbis ile uyumlu sürümünü kurun.
[çıkış kodu: 1]
```

## P3. Topluluk adaptörü: Nuclei, gerçek araç, lab'a karşı

`plugins/orbis-nuclei` ayrı bir paket olarak kuruldu ve onaylandı. Tarama nuclei 3.11.1 ile,
yalnızca depodaki **yerel lab şablonlarıyla** (`plugins/orbis-nuclei/lab-templates`); argv'de
zorunlu bayraklar (`-duc -ni -ept dns,whois`) görünür. Müdahaleci etiketler dışlandığı için risk
`active`; `intrusive` etiketli lab şablonu çalışmadı. Bulguların önem derecesi şablonların
kendisinden (F-0001 çekirdeğin `version-disclosure` kuralı, teknoloji gözleminden).

```text
$ pip -q install --disable-pip-version-check <orbis>/plugins/orbis-nuclei
[çıkış kodu: 0]

$ orbis plugin install orbis-nuclei --yes
╭─────────────────────────────────────────────── Plugin onayı ───────────────────────────────────────────────╮
│ orbis-nuclei 0.1.0  ·  community Summary: Nuclei adapter for orbis (template-based scanning with tag-based │
│ risk) entry points: nuclei = orbis_nuclei.adapter:NucleiAdapter                                            │
│ İncelenmemiş üçüncü taraf kod (community). Plugin platformla aynı süreçte ve aynı yetkide çalışır:         │
│ dosyalarınızı okuyabilir, ağa çıkabilir, süreç başlatabilir. orbis bunu engellemez; yalnızca güvendiğiniz  │
│ paketleri onaylayın.                                                                                       │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
✔ yüklendi nuclei 0.1.0 (community)
  ⚠ İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur.
[çıkış kodu: 0]

$ orbis plugin list --no-health
┏━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━┓
┃ ID       ┃ Sürüm ┃ Kaynak                     ┃ Güven     ┃ plugin_api ┃ Sağlık ┃ Durum      ┃
┡━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━┩
│ nmap     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ ffuf     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ whatweb  │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ httpx    │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ gobuster │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ dnsx     │ 1.0.0 │ builtin                    │ core      │ 1          │ —      │ ✔ yüklendi │
│ nuclei   │ 0.1.0 │ entry_point:orbis-nuclei   │ community │ 1          │ —      │ ✔ yüklendi │
│ acmescan │ 0.1.0 │ entry_point:orbis-acmescan │ community │ 1          │ —      │ ✔ yüklendi │
└──────────┴───────┴────────────────────────────┴───────────┴────────────┴────────┴────────────┘
⚠ nuclei: İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur.
⚠ acmescan: İncelenmemiş plugin: platformla aynı yetkide çalışan üçüncü taraf koddur.
[çıkış kodu: 0]

$ orbis scan run nuclei http://127.0.0.1:18080/ -p custom --raw-args -t <orbis>/plugins/orbis-nuclei/lab-templates -s info,low,medium -etags intrusive,dos,fuzz,bruteforce,brute-force --yes --no-explain
╭───────────────────────────────────────────── Komut önizlemesi ─────────────────────────────────────────────╮
│ nuclei -t <orbis>/plugins/orbis-nuclei/lab-templates -s info,low,medium -etags           │
│ intrusive,dos,fuzz,bruteforce,brute-force -duc -ni -ept dns,whois -nc -silent -or -ot -jsonl -o            │
│ <workspace>/scans/0002/raw.jsonl -u          │
│ http://127.0.0.1:18080/                                                                                    │
│                                                                                                            │
│ Araç         nuclei 3.11.1                                                                                 │
│ Profil       custom                                                                                        │
│ Risk         AKTİF (active)                                                                                │
│ Test türü    active-web                                                                                    │
│ Zaman aşımı  1800 sn                                                                                       │
│ Root         gerekmez ✔                                                                                    │
│ Tarama       0002                                                                                          │
│                                                                                                            │
│  Hedef                    Kapsam    Kural / neden                                                          │
│  http://127.0.0.1:18080/  ✔ izinli  include:r1                                                             │
│                                                                                                            │
│ Kapsama (coverage):                                                                                        │
│ nuclei_templates=severity:info,low,medium;tags:all;exclude:brute-force,bruteforce,dos,fuzz,intrusive       │
│ ⚠ Ham argümanlar (--raw-args) kullanılıyor: -t                                                             │
│ <orbis>/plugins/orbis-nuclei/lab-templates -s info,low,medium -etags                     │
│ intrusive,dos,fuzz,bruteforce,brute-force                                                                  │
╰────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
Tarama 0002: COMPLETED
  Süre: 0.2 sn
  Ayrıştırma: OK
  Gözlem: 7
  Envanter: +0 host, +0 servis, +1 endpoint, +0 teknoloji

Önerilen sonraki adımlar:
  [1] ffuf (standard) → http://127.0.0.1:18080/
  Önizlemek için: orbis suggest run <numara>
[çıkış kodu: 0]

$ orbis findings list
┏━━━━━━━━┳━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━━━━━━━┓
┃ #      ┃ Önem ┃ Başlık                     ┃ Konum                      ┃ Güven ┃ Durum ┃ Son görülme      ┃
┡━━━━━━━━╇━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━━━━━━━┩
│ F-0001 │ info │ Sunucu yazılımı sürümünü   │ http://127.0.0.1:18080/#n… │ firm  │ open  │ 2026-12-15 14:28 │
│        │      │ açıklıyor                  │                            │       │       │                  │
│ F-0002 │ info │ orbis lab - web server     │ http://127.0.0.1:18080/    │ firm  │ open  │ 2026-12-15 14:28 │
│        │      │ version [nginx]            │                            │       │       │                  │
│ F-0003 │ low  │ orbis lab - backup         │ http://127.0.0.1:18080/ba… │ firm  │ open  │ 2026-12-15 14:28 │
│        │      │ directory present          │                            │       │       │                  │
│        │      │ (forbidden)                │                            │       │       │                  │
│ F-0004 │ info │ orbis lab - page title     │ http://127.0.0.1:18080/    │ firm  │ open  │ 2026-12-15 14:28 │
└────────┴──────┴────────────────────────────┴────────────────────────────┴───────┴───────┴──────────────────┘
[çıkış kodu: 0]
```

Not: nuclei'nin bağımlılığı cdncheck süreç başlarken Google DNS'e veri göndermeyen bir UDP
`connect` yapar (kapatılamaz; ayrıntı `plugins/orbis-nuclei/README.md`,
`tests/integration/test_offline_guard.py`). Hedef IP olduğu için DNS sorgusu gerekmez.

# v1.0.0rc3: deep profili, NSE reddi, korelasyon Seviye 3, replay (İngilizce arayüz)

Tarih: 2026-12-22. Ortam: Linux, Python 3.14, temiz bir sanal ortama **PyPI'den**
`pip install orbis-recon==1.0.0rc3` (kaynak ağacı içe aktarılmadı); `ORBIS_LANG=en`, geçici
`ORBIS_HOME`. Araçlar: Nmap 7.993, httpx 1.13.0. Lab: `lab/gen-certs.sh && docker compose -f
lab/docker-compose.yml up -d --wait`; hedefler yalnızca `127.0.0.1:{12222,18080,18443}` ve
`127.0.0.2:{18443,18444}`. Çıktılar düzenlenmedi; yalnızca yerel yollar `<workspace>` ile
değiştirildi, süreler `…` ile kısaltıldı ve httpx önizlemesinin parametre satırları kırpıldı.
Komutlar depo kökünden çalıştırıldı. R2'deki üç komut, R7'den sonra aynı workspace'te ayrıca
çalıştırıldı (ilk denemede `--advanced` unutulmuştu); kayıt konu sırasıyla verildi.

## R1. Workspace ve kapsam

`127.0.0.2` yalnızca web testleri için (Seviye 3 "iki host, aynı uygulama" senaryosu).

```text
$ orbis --version
orbis 1.0.0rc3
[exit 0]

$ orbis init demo10 --accept-terms
╭──────────────────────────────────────── Responsible use ─────────────────────────────────────────╮
│ orbis must only be used against authorized targets (your own systems, tests with written         │
│ permission, lab and CTF environments).                                                           │
│ The scope manager is a guardrail, not a legal permission document. Unauthorized scanning is a    │
│ crime in many countries (e.g. Turkish Penal Code, TCK art. 243-245).                             │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
✔ Workspace created: demo10
  Location: <workspace>
  Next step: orbis scope add <target>
[exit 0]

$ orbis scope add 127.0.0.1 --tests active-discovery,active-web
✔ r1: include ip 127.0.0.1  [active-discovery, active-web]
[exit 0]

$ orbis scope add 127.0.0.2 --tests active-web
✔ r2: include ip 127.0.0.2  [active-web]
[exit 0]

$ orbis scope add 12222,18080,18443,18444 --kind port
✔ r3: include port 12222,18080,18443-18444  [passive, active-discovery, active-web, intrusive]
[exit 0]
```

## R2. Ham argümanda NSE reddedilir (1.0.0rc3, KIRICI)

Advanced Mode'da bile `-sC`, tek tireli `-script=…` ve `-sVC` kümesi çalıştırılmadan reddedilir.
Gerekçe hata iletisinde. (`--advanced` olmadan `--raw-args` zaten `E1000` "only in Advanced
Mode" ile reddedilir.)

```text
$ orbis scan services 127.0.0.1 --ports 18080 --advanced --raw-args=-sC --dry-run
✖ E1000  NSE scripts cannot be used as raw arguments: -sC
  Why:   NSE scripts can connect to hosts that did not pass the scope decision and can add new 
targets to the scan (for example newtargets, and the external and broadcast scripts).
  Fix:   Use the deep profile for the subset of the default scripts that does not contact outside 
services or broadcast.
  Details: orbis kb error E1000
[exit 2]

$ orbis scan services 127.0.0.1 --ports 18080 --advanced --raw-args=-script=http-title --dry-run
✖ E1000  NSE scripts cannot be used as raw arguments: -script=http-title
  Why:   NSE scripts can connect to hosts that did not pass the scope decision and can add new 
targets to the scan (for example newtargets, and the external and broadcast scripts).
  Fix:   Use the deep profile for the subset of the default scripts that does not contact outside 
services or broadcast.
  Details: orbis kb error E1000
[exit 2]

$ orbis scan services 127.0.0.1 --ports 18080 --advanced --raw-args=-sVC --dry-run
✖ E1000  NSE scripts cannot be used as raw arguments: -sVC
  Why:   NSE scripts can connect to hosts that did not pass the scope decision and can add new 
targets to the scan (for example newtargets, and the external and broadcast scripts).
  Fix:   Use the deep profile for the subset of the default scripts that does not contact outside 
services or broadcast.
  Details: orbis kb error E1000
[exit 2]
```

## R3. deep profili: sabit NSE ifadesi

İfade argv'de tek öğedir; risk `ACTIVE` ve onay değişmedi.

```text
$ orbis scan services 127.0.0.1 --ports 12222,18080,18443 --profile deep --yes
╭──────────────────────────────────────── Command preview ─────────────────────────────────────────╮
│ nmap -sV --script 'default and not (external or broadcast)' --max-rate 150 -p 12222,18080,18443  │
│ -oX <workspace>/scans/0001/raw.xml                                                               │
│ --stats-every 10s -- 127.0.0.1                                                                   │
│                                                                                                  │
│ Tool       nmap 7.993                                                                            │
│ Profile    deep                                                                                  │
│ Risk       ACTIVE (active)                                                                       │
│ Test type  active-discovery                                                                      │
│ Timeout    900 sn                                                                                │
│ Root       not required ✔                                                                        │
│ Scans      0001                                                                                  │
│                                                                                                  │
│  Target     Scope      Rule / reason                                                             │
│  127.0.0.1  ✔ allowed  include:r1                                                                │
│                                                                                                  │
│  Parametre                     Description                                                       │
│  -sV                           Finds the name and version of the service on each open port.      │
│  --script default and not (e…  Runs the given NSE scripts, categories or expression.             │
│  --max-rate 150                The maximum number of packets to send per second.                 │
│  -p 12222,18080,18443          Sets the ports to scan (e.g. 22,80,8000-8100).                    │
│  -oX <workspace>/…  Writes XML output to the given file.                                         │
│  --stats-every 10s             Prints progress at the given interval (e.g. 10s).                 │
│  --                            End of options: the values after it are only targets              │
│  127.0.0.1                     Target (passed the scope check)                                   │
│                                                                                                  │
│ Coverage: service_version=ports:12222,18080,18443, tcp_ports=ports:12222,18080,18443             │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
Scan 0001: COMPLETED
  Duration: … s
  Parsing: OK
  Observations: 13
  Inventory: +1 hosts, +3 services

Suggested next steps:
  [1] whatweb (standard) → http://127.0.0.1:18080/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  [2] ffuf (standard) → http://127.0.0.1:18080/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  [3] whatweb (standard) → https://127.0.0.1:18443/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  [4] ffuf (standard) → https://127.0.0.1:18443/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  To preview: orbis suggest run <number>
[exit 0]
```

## R4. httpx `--favicon`: her favicon ayrı hedef, ayrı kapsam kararı

```text
$ orbis scan web https://127.0.0.1:18443/ https://127.0.0.2:18443/ https://127.0.0.2:18444/ --tool httpx --favicon --yes
╭──────────────────────────────────────── Command preview ─────────────────────────────────────────╮
│ httpx -u https://127.0.0.1:18443/ -u https://127.0.0.2:18443/ -u https://127.0.0.2:18444/ -u     │
│ https://127.0.0.1:18443/favicon.ico -u https://127.0.0.2:18443/favicon.ico -u                    │
│ https://127.0.0.2:18444/favicon.ico -title -status-code -content-length -web-server -ip          │
│ -tech-detect -hash sha256 -tls-grab -rl 50 -json -o                                              │
│ <workspace>/scans/0002/raw.jsonl                                                                 │
│ -silent -no-color -duc                                                                           │
│                                                                                                  │
│ Tool       httpx 1.13.0                                                                          │
│ Profile    standard                                                                              │
│ Risk       ACTIVE-LIGHT (active-light)                                                           │
│ Test type  active-web                                                                            │
│ Timeout    600 sn                                                                                │
│ Root       not required ✔                                                                        │
│ Scans      0002                                                                                  │
│                                                                                                  │
│  Target                               Scope      Rule / reason                                   │
│  https://127.0.0.1:18443/             ✔ allowed  include:r1                                      │
│  https://127.0.0.2:18443/             ✔ allowed  include:r2                                      │
│  https://127.0.0.2:18444/             ✔ allowed  include:r2                                      │
│  https://127.0.0.1:18443/favicon.ico  ✔ allowed  include:r1                                      │
│  https://127.0.0.2:18443/favicon.ico  ✔ allowed  include:r2                                      │
│  https://127.0.0.2:18444/favicon.ico  ✔ allowed  include:r2                                      │
│                                                                                                  │
│  Parametre                     Description                                                       │
│  …                             (parametre açıklamaları kırpıldı)                                 │
│                                                                                                  │
│ Coverage: http_probe=default                                                                     │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
Scan 0002: COMPLETED
  Duration: … s
  Parsing: OK
  Observations: 12
  Inventory: +1 hosts, +2 services, +6 endpoints, +6 technologies

Suggested next steps:
  [1] whatweb (standard) → http://127.0.0.1:18080/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  [2] ffuf (standard) → http://127.0.0.1:18080/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  [3] whatweb (standard) → https://127.0.0.1:18443/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  [4] ffuf (standard) → https://127.0.0.1:18443/
      Gizli dizin ve dosyaları keşfetmek için (AKTİF: yoğun istek üretir)
  [5] whatweb (standard) → https://127.0.0.2:18443/
      Web servisinde hangi teknolojilerin çalıştığını öğrenmek için
  To preview: orbis suggest run <number>
[exit 0]
```

## R5. Korelasyon Seviye 3: öneri, birleştirme yalnızca onayla

`127.0.0.1:18443` ve `127.0.0.2:18443` aynı uygulama (aynı sertifika, gövde ve favicon);
`127.0.0.2:18444` farklı uygulama ve öneriye girmedi.

```text
$ orbis assets suggestions
┏━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┳━━━━━━━┓
┃ ID     ┃ A         ┃ B         ┃ Strong signals     ┃ Weak signals     ┃ State ┃
┡━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━╇━━━━━━━┩
│ S-0001 │ 127.0.0.1 │ 127.0.0.2 │ body, favicon, tls │ title, webserver │ open                    │
└────────┴───────────┴───────────┴────────────────────┴──────────────────┴───────┘
Nothing is merged automatically. Decide with: orbis assets suggestions accept <ID> [--canonical 
<record>] | reject <ID>
[exit 0]

$ orbis assets suggestions accept S-0001 --note same certificate and favicon in the lab
S-0001 accepted: 127.0.0.2 → 127.0.0.1 merged. Scope statuses stay separate. To undo: orbis assets 
unmerge 127.0.0.2
[exit 0]

$ orbis assets list
┏━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━┓
┃ Host                  ┃ Name      ┃ Scope ┃ Open services ┃ First seen       ┃ Last seen        ┃
┡━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━┩
│ 127.0.0.1             │ localhost │ ✔     │ 3             │ 2026-12-22 02:29 │ 2026-12-22 02:29  │
│ 127.0.0.2 → 127.0.0.1 │           │ ✔     │ 2             │ 2026-12-22 02:29 │ 2026-12-22 02:29  │
└───────────────────────┴───────────┴───────┴───────────────┴──────────────────┴──────────────────┘
[exit 0]
```

## R6. Replay: hedefe gitmeden yeniden ayrıştırma

İlk çalıştırma doğrulanmış ham çıktıyı aynı parser'la ayrıştırır; fark yok. Ardından
`scans/0001/raw.xml`'in sonuna elle bir satır eklendi (`<!-- tampered -->`): replay özeti
uyuşmayan çıktıyı reddeder. Dosya sonra yedekten geri konuldu.

```text
$ orbis replay run 0001
Replay P-0001: scan 0001, nmap_xml@1 → nmap_xml@1, 13 observations (OK)
Inventory unchanged. Compare: orbis replay diff 0001 P-0001
[exit 0]

$ orbis replay diff 0001
Replay P-0001 (nmap_xml@1 → nmap_xml@1): +0 −0 ~0 =8
  CHANGE    TYPE    SUBJECT    ATTRIBUTES  
[exit 0]

$ orbis replay list
  REPLAY    SCAN    PARSER        OBSERVATIONS    STATE  
  P-0001    0001    nmap_xml@1    13              ready  
[exit 0]

$ orbis replay run 0001
✖ E6003  Raw output digest does not match the record: scans/0001/raw.xml
  Why:   Recorded: 1ab75a5707cba04da7efe0a0c056aadfa837e6bb7ee084b15a350e703d03c217; file: 
a93731576d6870fd2fea5df48e762a58f5addb00aea29b3902e9824fc72e8d1f. The file changed after the scan.
  Fix:   Restore it from a workspace backup; replay does not work on unverifiable output.
  Details: orbis kb error E6003
[exit 1]
```

## R7. Rapor

```text
$ orbis report generate --format html
✔ Report: <workspace>/reports/rapor-20261222T022948Z.html
  SHA-256: 628fad8e425c7983fcccfa1de2d43f44437183f5a21edc3f80fba30f77a88090
[exit 0]
```

Varsayılan rapor adı bu kayıtta `rapor-<zaman>`; 1.0.0rc6'dan beri `report-<zaman>`.

## R8. Bu demoda görülenler (1.0.0rc3'te; sonradan düzeltildi)

İngilizce arayüzde Türkçe kalan metinler. Bu kayıt 1.0.0rc3 çıktısıdır; aşağıdakiler sonraki
sürüm adayında düzeltildi (`fix/english-ui-gaps`, `tests/unit/test_english_ui.py`):

- Komut önizlemesi: tablo başlığı `Parametre`, zaman aşımı birimi `sn`, etiket `Scans`
  (tekil `Scan` olmalı).
- Öneri gerekçeleri (`Web servisinde hangi teknolojilerin…`) ve `findings list`'te bulgu
  başlıkları ile `Konum` sütun başlığı (hızlı başlangıç yürüyüşünde görüldü).
- `Inventory: +1 hosts`: tekil/çoğul ayrımı yok.

Aynı gün aynı PyPI paketiyle [hızlı başlangıç](en/quickstart.md) da lab'a karşı adım adım
yürütüldü: 12 komutun hepsi çıkış kodu 0.
