# Uçtan uca demo — orbis v0.3.0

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
docker compose -p orbis-demo -f lab/docker-compose.yml up -d --wait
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
